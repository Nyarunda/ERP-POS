"""Onboard a Shop: one form instead of five. It registers the shop, gives it a subscription, starts its free trial
(or records its first payment, or marks it internal), claims its address, and approves it and queues its site.

Every step goes through the same guarded functions an operator would press one by one (api.register_client,
onboarding.approve_client, api.queue_provisioning, ...), in one transaction: if any step is refused, nothing is kept,
and the operator is told which step and why. The provisioner still checks everything again before it builds.
"""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, nowdate

from pos_control import policy

STARTS = ("Free trial", "Paid", "Internal / Demo")
WHEN = ("build", "approval", "draft")  # approve and build now / send for approval / keep as a draft
PAY_MODES = ("M-Pesa", "Bank Transfer", "Cheque", "Cash")


def _admin():
    if frappe.session.user == "Guest" or not ({"System Manager", "Platform Admin"} & set(frappe.get_roles())):
        frappe.throw(_("Platform administrator access required"), frappe.PermissionError)


def suggest_slug(company_name: str) -> str:
    """'Mama Mboga Supermarket Ltd' -> 'mama-mboga'. Drops the generic words a shop's name usually has."""
    words = re.sub(r"[^a-z0-9\s-]", "", (company_name or "").lower().replace("&", " and ")).split()
    generic = {"the", "and", "of", "company", "co", "ltd", "limited", "plc", "llc", "inc", "group", "holdings",
               "supermarket", "supermarkets", "minimarket", "mini", "market", "shop", "shops", "stores", "store",
               "duka", "wholesale", "wholesalers", "retail", "retailers", "enterprises", "enterprise", "general",
               "traders", "trading", "investments", "kenya", "africa"}
    keep = [w for w in words if w not in generic] or words
    slug = "-".join(keep[:3]).strip("-")
    if slug and not slug[0].isalpha():
        slug = "s-" + slug
    return slug[:40]


@frappe.whitelist(methods=["GET"])
def check_slug(slug: str | None = None, company_name: str | None = None, domain: str | None = None):
    """Is this address free on `domain` (default: the platform's default domain)? Suggests one from the shop's name
    when no slug is given, and a free variant if taken."""
    _admin()
    from pos_control.api import offered_domains

    domain = (domain or "").strip().lower().rstrip(".") or offered_domains()[0]
    slug = (slug or suggest_slug(company_name or "")).strip().lower()
    problem = None
    if domain not in offered_domains():
        problem = f"{domain} is not one of the domains offered for new shops"
    elif not slug:
        problem = "Type the shop's name or an address"
    elif not policy.SLUG.fullmatch(slug):
        problem = "Use 3 to 49 lower-case letters, digits or hyphens, starting with a letter"
    elif policy.reserved_slug(slug, allow_demo=bool(frappe.flags.pos_demo_setup)):
        problem = "That name is reserved for the platform"
    elif frappe.db.exists("SaaS Client", slug):
        problem = f"Already used by {frappe.db.get_value('SaaS Client', slug, 'company_name')}"
    elif frappe.db.exists("SaaS Domain", f"{slug}.{domain}"):
        problem = "That address is already claimed"
    alternative = None
    if problem and slug and policy.SLUG.fullmatch(slug + "-2"):
        for n in range(2, 30):
            candidate = f"{slug}-{n}"
            if not frappe.db.exists("SaaS Client", candidate):
                alternative = candidate
                break
    return {"slug": slug, "ok": not problem, "problem": problem, "alternative": alternative, "domain": domain,
            "host": f"{slug}.{domain}" if slug else None}


@frappe.whitelist(methods=["GET"])
def options():
    """What the Onboard a Shop form offers, and what it should warn about before anyone presses Save."""
    _admin()
    from pos_control import onboarding
    from pos_control.api import offered_domains, platform_domain

    s = frappe.get_cached_doc("Control Settings")
    plans = frappe.get_all("SaaS Plan", filters={"enabled": 1}, fields=["name", "monthly_price", "max_tills", "description"],
                           order_by="monthly_price asc")
    return {
        "platform_domain": platform_domain(),
        "platform_domains": offered_domains(),
        "plans": plans,
        "defaults": {"plan": s.get("default_plan") if s.get("default_plan") in [p.name for p in plans] else (plans[0].name if plans else None),
                     "trial_days": cint(s.get("default_trial_days")) or 14,
                     "start": s.get("default_start") or "Free trial",
                     "when": "build" if cint(s.get("build_on_onboard") if s.get("build_on_onboard") is not None else 1) else "approval",
                     "months": 1},
        "currency": "KES",
        "environment_problem": onboarding.environment_problem(),
        "pay_modes": list(PAY_MODES),
    }


def _step(steps, label, fn, *args, **kwargs):
    """Run one step; on refusal, say which step it was (the whole transaction is rolled back by the caller)."""
    try:
        out = fn(*args, **kwargs)
    except frappe.ValidationError as e:
        frappe.clear_messages()
        raise frappe.ValidationError(f"{label}: {e}") from e
    steps.append(label)
    return out


@frappe.whitelist(methods=["POST"])
def onboard_company(company_name: str, admin_email: str, plan: str, start: str = "Free trial", slug: str | None = None, contact_phone: str | None = None,
                   trial_days: str | None = None, months: str | None = None, amount: str | None = None, payment_mode: str = "M-Pesa", payment_ref: str | None = None, note: str | None = None,
                   custom_domain: str | None = None, when: str = "build", platform_domain: str | None = None):
    """Register a shop and take it as far as `when` says, in one transaction. Returns what was done and what is next."""
    _admin()
    from pos_control import api, onboarding

    on_domain = (platform_domain or "").strip().lower().rstrip(".") or api.platform_domain()
    company_name = (company_name or "").strip()
    if start not in STARTS:
        frappe.throw(f"Start must be one of {', '.join(STARTS)}", frappe.ValidationError)
    if when not in WHEN:
        frappe.throw(_("Choose build, approval or draft"), frappe.ValidationError)
    if not plan or not frappe.db.get_value("SaaS Plan", plan, "enabled"):
        frappe.throw(_("Choose an enabled plan"), frappe.ValidationError)
    slug = (slug or suggest_slug(company_name)).strip().lower()
    free = check_slug(slug, domain=on_domain)
    if not free["ok"]:
        frappe.throw(f"Address {slug}: {free['problem']}", frappe.ValidationError)
    if start == "Paid" and not (payment_ref or "").strip():
        frappe.throw(_("Enter the payment reference (e.g. the M-Pesa code) for a paid start"), frappe.ValidationError)
    if (custom_domain or "").strip():
        frappe.throw(_("A shop's own domain is not offered yet: leave it empty"), frappe.ValidationError)
    if payment_mode not in PAY_MODES:
        frappe.throw(f"Payment mode must be one of {', '.join(PAY_MODES)}", frappe.ValidationError)

    steps, warnings = [], []
    today = nowdate()
    who = frappe.utils.get_fullname(frappe.session.user)

    # 1. the shop and its own address
    client = _step(steps, "Register the shop", api.register_client, company_name, slug, (admin_email or "").strip(),
                   contact_phone)
    frappe.db.set_value("SaaS Client", client, "platform_domain", on_domain, update_modified=False)
    _step(steps, f"Claim {slug}.{on_domain}", api.request_domain, client, f"{slug}.{on_domain}")

    # 2. its subscription, linked to the shop so every screen shows it
    days = max(1, cint(trial_days) or 14)
    n = max(1, cint(months) or 1)
    paid = start == "Paid"
    sub = frappe.get_doc({"doctype": "SaaS Subscription", "client": client, "plan": plan,
                          "status": "Active" if paid else "Trial", "starts_on": today,
                          "ends_on": add_days(add_months(today, n), -1) if paid
                          else add_days(today, days - 1) if start == "Free trial" else None,
                          # until the billing release: the payment is recorded on the subscription itself
                          "external_payment_ref": f"{payment_mode} {payment_ref.strip()}"
                          + (f" ({flt(amount):,.2f})" if flt(amount) > 0 else "") if paid else None})
    _step(steps, f"Subscribe to {plan}", sub.insert)
    frappe.db.set_value("SaaS Client", client, "subscription", sub.name, update_modified=False)

    # 3. why it may have a site: a free trial, an internal shop, or a payment (recorded with the subscription above)
    invoice = payment = None
    if paid:
        steps.append(f"Record the payment {payment_ref.strip()} for {n} month(s)")
    elif start == "Free trial":
        _step(steps, f"Approve a {days}-day free trial", onboarding.grant_billing_exception, sub.name, onboarding.FREE_TRIAL,
              (note or "").strip() or f"{days}-day free trial, set up through Onboard a Shop by {who}")
    elif start == "Internal / Demo":
        _step(steps, "Mark it internal / demo", onboarding.grant_billing_exception, sub.name, onboarding.INTERNAL,
              (note or "").strip() or f"Internal or demo shop, set up through Onboard a Shop by {who}")
    domain = None  # a shop's own domain comes in a later release

    # 5. approve and build, or leave it for another admin
    if when in ("build", "approval"):
        _step(steps, "Send for approval", onboarding.submit_for_approval, client)
    job = None
    if when == "build":
        _step(steps, "Approve", onboarding.approve_client, client, (note or "").strip() or f"Approved through Onboard a Shop by {who}")
        company = frappe.get_doc("SaaS Client", client)
        refused = onboarding.problems(company)
        problem = onboarding.environment_problem()
        if refused:
            warnings.append("The site was not queued: " + "; ".join(refused) + ".")
        elif problem:
            warnings.append(f"The site was not queued, because this server may not build sites yet: {problem}. "
                            "Queue it from the shop once that is fixed.")
        else:
            job = _step(steps, "Queue the site", api.queue_provisioning, client, f"onboard-{client}-{frappe.generate_hash(length=8)}")

    return {"client": client, "subscription": sub.name, "invoice": invoice, "payment": payment, "job": job,
            "domain": domain, "status": frappe.db.get_value("SaaS Client", client, "status"),
            "host": f"{slug}.{on_domain}", "steps": steps, "warnings": warnings}
