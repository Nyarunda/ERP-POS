"""Authenticated control-plane APIs for the ERP-POS platform; no web-facing shell execution."""

from __future__ import annotations

import re
import secrets

import frappe
from frappe import _
from frappe.utils import now_datetime

from pos_control import config, policy
from pos_control.policy import HOST, RESERVED, SLUG  # noqa: F401  (re-exported for callers and tests)

DEFAULT_PLATFORM_DOMAIN = "example.com"  # until the platform domain is set (production refuses to build on it)


def _clean(domain) -> str:
    return (domain or "").strip().lower().rstrip(".")


def _domain_rows() -> list:
    """Control Settings > Platform Domains, as [{domain, enabled, is_default}]."""
    if not frappe.db.exists("DocType", "Control Platform Domain"):
        return []
    return [r for r in frappe.get_all("Control Platform Domain", filters={"parenttype": "Control Settings"},
                                      fields=["domain", "enabled", "is_default"], order_by="idx asc")
            if _clean(r.domain)]


def platform_domain() -> str:
    """The default domain company subdomains live under: `pos_platform_domain` in site_config, else the Default in
    Control Settings > Platform Domains, else the Platform Domain field, else example.com."""
    if frappe.conf.get("pos_platform_domain"):
        return _clean(frappe.conf.get("pos_platform_domain"))
    for r in _domain_rows():
        if r.enabled and r.is_default:
            return _clean(r.domain)
    return _clean(config.get("pos_platform_domain") or DEFAULT_PLATFORM_DOMAIN)


def offered_domains() -> list[str]:
    """Domains a new shop can be put on: the default first, then the other enabled ones."""
    out = [platform_domain()]
    for r in _domain_rows():
        if r.enabled and _clean(r.domain) not in out:
            out.append(_clean(r.domain))
    return out


def known_domains() -> list[str]:
    """Every platform domain a shop may already be on (disabled ones too, and the legacy single domain), so existing
    shops keep their addresses."""
    out = list(offered_domains())
    for d in [r.domain for r in _domain_rows()] + [config.get("pos_platform_domain"), DEFAULT_PLATFORM_DOMAIN]:
        if _clean(d) and _clean(d) not in out:
            out.append(_clean(d))
    return out


def client_domain(client) -> str:
    """The platform domain this shop's address is on."""
    name = client if isinstance(client, str) else client.name
    return _clean(frappe.db.get_value("SaaS Client", name, "platform_domain")) or platform_domain()


def _admin():
    if frappe.session.user == "Guest" or not ({"System Manager", "Platform Admin"} & set(frappe.get_roles())):
        frappe.throw(_("Platform administrator access required"), frappe.PermissionError)


def _hostname(value):
    host = (value or "").strip().lower().rstrip(".")
    if not policy.is_hostname(host):
        frappe.throw(_("Invalid DNS hostname"), frappe.ValidationError)
    return host


@frappe.whitelist(methods=["POST"])
def register_client(company_name: str, slug: str, admin_email: str, contact_phone: str | None = None):
    _admin()
    slug = (slug or "").strip().lower()
    if not SLUG.fullmatch(slug) or policy.reserved_slug(slug, allow_demo=bool(frappe.flags.pos_demo_setup)):
        frappe.throw(_("Invalid or reserved client slug"), frappe.ValidationError)
    if not company_name or not frappe.utils.validate_email_address(admin_email):
        frappe.throw(_("Shop name and a valid email are required"), frappe.ValidationError)
    if frappe.db.exists("SaaS Client", slug):
        frappe.throw(_("Slug already taken"), frappe.ValidationError)
    name = frappe.get_doc({"doctype": "SaaS Client", "company_name": company_name,
        "slug": slug, "admin_email": admin_email, "contact_phone": (contact_phone or "").strip() or None,
        "platform_domain": platform_domain(), "status": "Draft"}).insert().name
    return name


@frappe.whitelist(methods=["POST"])
def request_domain(client: str, hostname: str):
    """Claim a hostname for a shop. The shop's own platform subdomain is verified at once (the platform owns
    that DNS); a custom domain stays Pending Verification until verify_domain finds the TXT record."""
    _admin()
    company = frappe.get_doc("SaaS Client", client)
    company.check_permission("read")
    host = _hostname(hostname)
    bases = known_domains()
    if host in policy.reserved_hosts(*bases, allow_demo=bool(frappe.flags.pos_demo_setup) and company.slug == policy.DEMO_SLUG):
        frappe.throw(_("Reserved platform hostname"), frappe.ValidationError)
    base = policy.managed_base(host, bases)
    managed = bool(base)
    if managed and host != f"{company.slug}.{base}":
        frappe.throw(_("Only the shop's reserved subdomain is allowed"), frappe.PermissionError)
    if not managed:
        frappe.throw(_("A shop's own domain is not offered yet"), frappe.ValidationError)
    if frappe.db.exists("SaaS Domain", host):
        frappe.throw(_("Hostname already registered"), frappe.ValidationError)
    token = secrets.token_urlsafe(32)
    domain = frappe.get_doc({"doctype": "SaaS Domain", "client": client, "hostname": host,
        "domain_type": "Platform Subdomain" if managed else "Custom Domain",
        "status": "Verified" if managed else "Pending Verification",
        "verified_on": now_datetime() if managed else None,
        "verification_token": token}).insert()
    return {"domain": domain.name, "hostname": host, "status": domain.status,
        "verification_record": None if managed else policy.VERIFICATION_PREFIX + host,
        "verification_value": None if managed else token}


@frappe.whitelist(methods=["POST"])
def queue_provisioning(client: str, request_key: str):
    _admin()
    company = frappe.get_doc("SaaS Client", client)
    company.check_permission("read")
    if company.status not in ("Approved", "Pending", "Failed"):
        frappe.throw(_("Only an approved shop can be queued for provisioning"), frappe.ValidationError)
    if not request_key or len(request_key) > 100 or not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", request_key):
        frappe.throw(_("Invalid idempotency key"), frappe.ValidationError)

    def existing_job():
        row = frappe.db.get_value("SaaS Provisioning Job", {"idempotency_key": request_key}, ["name", "client"], as_dict=True)
        if row and row.client != client:
            frappe.throw(_("Key already allocated to another client"), frappe.PermissionError)
        return row.name if row else None

    # Serialize provisioning for one client, including distinct idempotency keys.
    # The lock is held until the request transaction commits.
    frappe.db.sql("SELECT name FROM `tabSaaS Client` WHERE name = %s FOR UPDATE", (client,))
    name = existing_job()
    if name:
        return name
    from pos_control import onboarding

    company = frappe.get_doc("SaaS Client", client)  # as it is now that we hold the lock
    refused = onboarding.problems(company, lock=True)
    if refused:
        frappe.throw(_("Cannot queue this shop: {0}").format("; ".join(refused)), frappe.ValidationError)
    # A job under this same key is not a competitor: it is the answer (its insert may not be visible to this
    # transaction's snapshot yet, in which case the duplicate-key handling below returns it). A locking read:
    # after waiting for the client lock, a plain read would miss a job the other request just committed.
    active = frappe.db.sql(
        "SELECT name FROM `tabSaaS Provisioning Job` WHERE client = %s AND action = 'Create Site' "
        "AND status IN ('Queued', 'Running') AND idempotency_key != %s LIMIT 1 FOR UPDATE", (client, request_key))
    active = active[0][0] if active else None
    if active:
        frappe.throw(f"An active provisioning job already exists: {active}", frappe.ValidationError)
    try:
        job = frappe.get_doc({"doctype": "SaaS Provisioning Job", "client": client,
            "idempotency_key": request_key, "action": "Create Site", "status": "Queued"}).insert()
    except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
        # Another request with the same key won the race: answer with its job
        frappe.db.rollback()
        return existing_job()
    if company.status != "Pending":
        company.status = "Pending"
        company.save()
    from pos_control import provisioner

    provisioner.enqueue(job.name)  # no-op unless the local provisioner is switched on
    # The privileged infrastructure provisioner must independently validate and claim this job.
    # Merely queueing a job does NOT create a site or run an OS command.
    return job.name


@frappe.whitelist(methods=["POST"])
def record_job_result(job: str, status: str, error: str | None = None):
    """Move a provisioning job on (Running / Succeeded / Failed) and its client with it.

    Called by the operator today; the privileged provisioner will call it once it has its own credentials."""
    _admin()
    doc = frappe.get_doc("SaaS Provisioning Job", job)
    doc.check_permission("write")
    if not policy.can_move(policy.JOB_TRANSITIONS, doc.status, status):
        frappe.throw(f"A {doc.status} job cannot become {status}", frappe.ValidationError)
    if doc.action == "Create Site" and status == "Succeeded":
        frappe.throw(
            _("Site activation requires the infrastructure provisioner; completion is disabled until verified provisioning is implemented"),
            frappe.ValidationError,
        )
    updates = {"status": status}
    if status == "Running":
        updates["attempts"] = (doc.attempts or 0) + 1
    if status == "Failed":
        updates["last_error"] = (error or "")[:10000] or "Failed without a message"
    doc.db_set(updates)
    client_status = policy.JOB_EFFECT.get((doc.action, status))
    if client_status:
        client = frappe.get_doc("SaaS Client", doc.client)
        if client.status != client_status:
            client.status = client_status
            client.save()
    return {"job": doc.name, "status": status, "client_status": client_status}


@frappe.whitelist(methods=["POST"])
def set_client_status(client: str, status: str, reason: str | None = None):
    """Operator switch: suspend or resume a shop. Other changes go through provisioning jobs."""
    _admin()
    if status not in ("Suspended", "Active"):
        frappe.throw(_("Only Suspended or Active can be set by hand"), frappe.ValidationError)
    doc = frappe.get_doc("SaaS Client", client)
    changed = doc.status != status
    doc.status = status
    doc.flags.via_status_switch = True
    frappe.db.savepoint("client_status")
    doc.save()  # SaasClient.validate refuses moves the policy does not allow
    if changed:
        from pos_control import suspension

        # the shop's own site must really stop (or start): otherwise this status would be untrue
        try:
            suspension.apply(doc.name, status == "Suspended", reason)
        except Exception:
            frappe.db.rollback(save_point="client_status")  # the status change only
            try:
                suspension.apply(doc.name, status != "Suspended")  # put the site back as it was
            except Exception:
                frappe.log_error(title=f"Could not put {client}'s site back after a failed {status.lower()}")
            raise
        from pos_control import communications

        communications.status_changed(doc.name, status, reason)
    return {"client": doc.name, "status": doc.status}


@frappe.whitelist(methods=["GET"])
def overview():
    """The Control Center page's counts (platform admins only)."""
    _admin()
    count = frappe.db.count
    return {
        "shops": count("SaaS Client"),
        "active": count("SaaS Client", {"status": "Active"}),
        "onboarding": count("SaaS Client", {"status": ["in", ["Draft", "Pending Approval", "Approved", "Pending",
                                                             "Provisioning"]]}),
        "suspended": count("SaaS Client", {"status": "Suspended"}),
        "failed": count("SaaS Client", {"status": "Failed"}),
        "trials": count("SaaS Subscription", {"status": "Trial"}),
        "paying": count("SaaS Subscription", {"status": "Active"}),
        "platform_domain": platform_domain(),
    }


@frappe.whitelist(methods=["GET"])
def platform_info():
    """What the admin screens need to preview hostnames before a domain is claimed."""
    _admin()
    return {"platform_domain": platform_domain(), "reserved": sorted(RESERVED),
            "overrides": {key: frappe.conf.get(key) not in (None, "") for key in config.SETTINGS}}


@frappe.whitelist(methods=["POST"])
def provision_now(job: str):
    """Hand a queued Create Site job to the local provisioner's background worker."""
    _admin()
    from pos_control import provisioner

    if not provisioner.enabled():
        frappe.throw(_("The local provisioner is not switched on (pos_local_provisioner in site_config)"), frappe.ValidationError)
    if frappe.db.get_value("SaaS Provisioning Job", job, "status") != "Queued":
        frappe.throw(_("Only a Queued job can be provisioned"), frappe.ValidationError)
    provisioner.enqueue(job)
    return {"job": job, "status": "Queued for the provisioner"}


@frappe.whitelist(methods=["POST"])
def site_access(client: str):
    """Where a provisioned shop site is and its Administrator password (platform admins only)."""
    _admin()
    from frappe.utils.password import get_decrypted_password

    doc = frappe.get_doc("SaaS Client", client)
    doc.check_permission("read")
    if not doc.canonical_site:
        frappe.throw(_("This shop has no site yet"), frappe.ValidationError)
    return {"site": doc.canonical_site, "user": "Administrator",
            "password": get_decrypted_password("SaaS Client", client, "site_admin_password", raise_exception=False)}


@frappe.whitelist(methods=["POST"])
def process_queue_now():
    """Manual run of the provisioner's 5-minute check: hand waiting jobs to a worker, fail abandoned ones."""
    _admin()
    from pos_control import provisioner

    if not provisioner.enabled():
        frappe.throw(_("The local provisioner is not switched on (pos_local_provisioner in site_config)"), frappe.ValidationError)
    return {"handed_to_worker": provisioner.process_queue()}


@frappe.whitelist(methods=["POST"])
def provision_client_now(client: str):
    """Manual nudge for a shop stuck in Pending: hand its queued Create Site job to the provisioner."""
    _admin()
    job = frappe.db.get_value("SaaS Provisioning Job", {"client": client, "action": "Create Site", "status": "Queued"},
                              "name", order_by="creation desc")
    if not job:
        frappe.throw(_("This shop has no queued site job. Use Queue Provisioning."), frappe.ValidationError)
    return provision_now(job)


def _background_job_status(job_id):
    """The background (RQ) job's own status: queued, started, finished, failed... or None if there is none."""
    try:
        from frappe.utils.background_jobs import get_job

        job = get_job(job_id)
        return job.get_status() if job else None
    except Exception:
        return None


@frappe.whitelist(methods=["GET"])
def provisioning_progress(client: str):
    """What the provisioning dialog shows: the shop's latest site job, where it is, and why it stopped if it did."""
    _admin()
    company = frappe.get_doc("SaaS Client", client)
    company.check_permission("read")
    job = frappe.db.get_value("SaaS Provisioning Job", {"client": client, "action": "Create Site"},
                              ["name", "status", "attempts", "last_error", "environment", "creation", "modified"],
                              as_dict=True, order_by="creation desc")
    try:
        from frappe.utils.background_jobs import get_workers

        workers = len(get_workers())
    except Exception:
        workers = None  # Redis not reachable: unknown
    from pos_control import provisioner

    out = {"client_status": company.status, "site": company.canonical_site, "workers": workers,
           "local_provisioner": provisioner.enabled(), "now": str(now_datetime()), "job": None}
    if job:
        error = (job.last_error or "").strip()
        refused = error.startswith("Refused:")
        out["job"] = {
            "name": job.name, "status": job.status, "attempts": job.attempts, "environment": job.environment,
            "queued_on": str(job.creation), "updated_on": str(job.modified), "refused": refused,
            # a refusal's reasons, or the error's first useful line (not a traceback's header or frames)
            "reasons": [r.strip().rstrip(".") for r in error[len("Refused:"):].split(";") if r.strip()] if refused else [],
            "error": next((line.strip() for line in error.splitlines()
                           if line.strip() and not line.startswith(("Traceback", "  File", "    "))), "")[:300],
            # what became of a half-made site (provisioner._drop_partial_site's line), if anything was made
            "cleanup": next((line.strip() for line in error.splitlines() if "partly created site" in line), ""),
            "worker_job": _background_job_status(f"pos-provision-{job.name}"),
        }
    return out


@frappe.whitelist(methods=["GET"])
def plan_summary(plan: str):
    """Who is on a plan and what it earns."""
    _admin()
    by_status = {}
    for status in frappe.get_all("SaaS Subscription", filters={"plan": plan}, pluck="status"):
        by_status[status] = by_status.get(status, 0) + 1
    price = frappe.db.get_value("SaaS Plan", plan, "monthly_price") or 0
    return {"by_status": by_status, "total": sum(by_status.values()), "mrr": price * by_status.get("Active", 0)}


@frappe.whitelist(methods=["GET"])
def subscription_summary(subscription: str):
    """What the subscription form shows next to its fields: the shop and the plan."""
    _admin()
    sub = frappe.get_doc("SaaS Subscription", subscription)
    client = frappe.db.get_value("SaaS Client", sub.client, ["company_name", "status", "canonical_site"], as_dict=True) or {}
    plan = frappe.db.get_value("SaaS Plan", sub.plan, ["monthly_price", "max_tills", "enabled"], as_dict=True) or {}
    return {"client": client, "plan": plan, "next": sorted(policy.SUBSCRIPTION_TRANSITIONS.get(sub.status, ()))}


@frappe.whitelist(methods=["POST"])
def set_subscription_status(subscription: str, status: str):
    """Operator switch (Past Due, Grace, Suspended, Cancelled). Active comes from Record Payment."""
    _admin()
    doc = frappe.get_doc("SaaS Subscription", subscription)
    if status == "Active":
        frappe.throw(_("A subscription becomes Active when you record its payment (Record Payment)"), frappe.ValidationError)
    doc.status = status
    doc.save()  # SaaSSubscription.validate refuses moves the policy does not allow
    return {"subscription": doc.name, "status": doc.status}


@frappe.whitelist(methods=["POST"])
def record_payment(subscription: str, reference: str, months: int = 1, mode: str = "M-Pesa", amount: float = 0):
    """Until the billing release: record a payment made outside the system and extend the subscription by `months`
    from its end (or from today if it has ended or is a trial). The subscription becomes Active."""
    _admin()
    from frappe.utils import add_days, add_months, cint, flt, getdate, nowdate

    reference = (reference or "").strip()
    if len(reference) < 4:
        frappe.throw(_("Enter the payment reference (e.g. the M-Pesa code)"), frappe.ValidationError)
    months = cint(months)
    if months < 1 or months > 36:
        frappe.throw(_("Months must be between 1 and 36"), frappe.ValidationError)
    doc = frappe.get_doc("SaaS Subscription", subscription, for_update=True)
    if doc.status == "Cancelled":
        frappe.throw(_("A cancelled subscription cannot be renewed: start a new one"), frappe.ValidationError)
    today = getdate(nowdate())
    start = add_days(doc.ends_on, 1) if doc.status != "Trial" and doc.ends_on and getdate(doc.ends_on) >= today else today
    doc.ends_on = add_days(add_months(start, months), -1)
    doc.external_payment_ref = f"{mode} {reference}" + (f" ({flt(amount):,.2f})" if flt(amount) > 0 else "")
    doc.status = "Active"
    doc.flags.via_record_payment = True
    doc.save()
    doc.add_comment("Info", f"Payment {mode} {reference} recorded by {frappe.session.user}: {months} month(s), "
                            f"paid until {doc.ends_on}.")
    return {"subscription": doc.name, "status": doc.status, "ends_on": str(doc.ends_on)}


@frappe.whitelist(methods=["GET"])
def operations_queue(per_group: int = 3):
    """What needs an operator, grouped, newest first: each group's total, a few items naming the shop, and the list
    filters behind "View all". Every group is always present, so a busy one never hides another."""
    _admin()
    per_group = max(1, min(int(per_group), 10))
    names = {}

    def company(client):
        if client not in names:
            names[client] = frappe.db.get_value("SaaS Client", client, "company_name") or client
        return names[client]

    def last_error(client):
        error = frappe.db.get_value("SaaS Provisioning Job", {"client": client, "status": "Failed"}, "last_error",
                                    order_by="modified desc") or ""
        return next((line.strip() for line in error.splitlines() if line.strip()), "")[:140]

    groups = []
    for key, label, severity, doctype, filters, fields, describe in (
        ("failed_sites", "Sites that could not be created", "critical", "SaaS Client", {"status": "Failed"},
         ["name", "company_name", "modified"], lambda r: (r.company_name, last_error(r.name) or r.name)),
        ("approval", "Shops waiting for approval", "warning", "SaaS Client", {"status": "Pending Approval"},
         ["name", "company_name", "modified"], lambda r: (r.company_name, r.name)),
        ("creating", "Sites being created", "info", "SaaS Client", {"status": ["in", ["Pending", "Provisioning"]]},
         ["name", "company_name", "status", "modified"], lambda r: (r.company_name, r.status)),
    ):
        rows = frappe.get_all(doctype, filters=filters, fields=fields, order_by="modified desc", limit_page_length=per_group)
        items = []
        for row in rows:
            name_of_company, detail = describe(row)
            items.append({"doctype": doctype, "name": row.name, "company": name_of_company, "detail": detail,
                          "modified": str(row.modified)})
        groups.append({"key": key, "label": label, "severity": severity, "doctype": doctype, "filters": filters,
                       "count": frappe.db.count(doctype, filters), "items": items})
    return {"groups": groups, "total": sum(g["count"] for g in groups)}


def has_app_permission():
    """The Control Center tile on the apps screen: platform admins only."""
    return frappe.session.user != "Guest" and bool({"System Manager", "Platform Admin"} & set(frappe.get_roles()))
