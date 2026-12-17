"""The welcome email a shop's contact gets when its site is ready.

It carries the site's address, their username and a one-time link to set their own password (created on the shop's
site by supermarket_ke.first_admin, valid 24 hours): no password is sent by email. Sent automatically when
provisioning succeeds; platform admins can send it again from the shop (a fresh link each time).
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import escape_html, now_datetime

from pos_control import provisioner


def _first_admin(site, email, full_name):
    """Run supermarket_ke.first_admin.create on the shop's site; returns its {"user", "link", "hours"}."""
    kwargs = repr({"email": email, "full_name": full_name})
    out = provisioner._frappe_cli("--site", site, "execute", "supermarket_ke.first_admin.create", "--kwargs", kwargs,
                                  timeout=180)
    for line in reversed(out.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            data = json.loads(line)
            if data.get("link"):
                return data
    raise provisioner.ProvisioningError(f"The shop's site did not return a set-password link for {email}")


def _plan_rows(client):
    """The plan, its tills and price, and when the trial or paid period ends: for the welcome email."""
    from frappe.utils import fmt_money, formatdate

    name = client.subscription or frappe.db.get_value("SaaS Subscription", {"client": client.name}, "name",
                                                       order_by="creation desc")
    if not name:
        return []
    sub = frappe.db.get_value("SaaS Subscription", name, ["plan", "status", "ends_on"], as_dict=True)
    plan = frappe.db.get_value("SaaS Plan", sub.plan, ["monthly_price", "max_tills"], as_dict=True) or {}
    tills = plan.get("max_tills")
    rows = [("Plan", f"{sub.plan}" + (f", {tills} till{'s' if tills != 1 else ''}" if tills else "")
             + (f" (KES {fmt_money(plan.get('monthly_price'), precision=0)} a month)" if plan.get("monthly_price") else ""))]
    if sub.ends_on:
        rows.append(("Free trial ends" if sub.status == "Trial" else "Paid until", formatdate(sub.ends_on)))
    return rows


def render(company_name, site, user, link, hours, plan_rows=()):
    """The welcome email's HTML."""
    from pos_control.communications import _contact, brand, email_html, link as a

    scheme = "http" if site.endswith(".localhost") else "https"
    url = f"{scheme}://{site}"
    return email_html(
        f"Welcome to {brand().name}",
        f"<b>{escape_html(company_name)}</b> is ready. Here is everything you need to get started.",
        [("Your address", a(url)), ("The till", a(f"{url}/pos")), ("Your username", user), *plan_rows],
        button=("Set your password", link),
        blocks=[("Getting started", "<ol style=\"margin:0;padding-left:20px\"><li>Click <b>Set your password</b> above.</li>"
                 + f"<li>Sign in at {a(url)} and finish the ERPNext setup wizard (company, currency KES, VAT).</li>"
                 + "<li>Add your items and prices, your tills (POS Profiles) and your cashiers.</li>"
                 + "<li>Set up your M-Pesa till (Mpesa Till) and open the till at <b>/pos</b>.</li></ol>")],
        note=f"The password link works once and expires in {hours} hours. If it has expired, reply to this email and "
             "we will send a new one. " + _contact())


def _message(client, host, user, link, hours):
    return render(client.company_name or client.name, host, user, link, hours, _plan_rows(client))


def send(client_name):
    """Create the shop's admin user (or a fresh link for it) and email the welcome. Returns who it went to."""
    client = frappe.get_doc("SaaS Client", client_name)
    if client.status != "Active" or not client.canonical_site:
        frappe.throw(_("The shop's site is not ready yet"), frappe.ValidationError)
    if not client.admin_email:
        frappe.throw(_("The shop has no contact email"), frappe.ValidationError)
    site = client.canonical_site
    data = _first_admin(site, client.admin_email, client.company_name and f"{client.company_name} Owner")
    from pos_control import communications, domains

    host = domains.public_host(client.name) or site  # the shop's main custom domain once it is live
    subject = f"{client.company_name or client.name} is ready on {communications.brand().name}"
    sent_to = communications.send(client.name, subject, _message(client, host, data["user"], data["link"],
                                                                  data.get("hours") or 24), now=True)
    if sent_to:
        frappe.db.set_value("SaaS Client", client.name, "welcome_sent_on", now_datetime(), update_modified=False)
    return {"to": sent_to, "user": data["user"], "site": site}


def after_provisioning(client_name):
    """Called when a build succeeds. A failure to send never undoes the build: the platform admins are told instead."""
    from pos_control import communications

    if not communications.wanted("Welcome"):
        return {"skipped": "Welcome emails are off in Control Settings"}
    try:
        result = send(client_name)
        frappe.db.commit()
        return result
    except Exception as exc:
        frappe.db.rollback()
        reason = str(exc).splitlines()[0][:300] if str(exc) else exc.__class__.__name__
        log = frappe.log_error(title=f"Welcome email not sent for {client_name}", message=frappe.get_traceback())
        from pos_control.alerts import notify_admins

        notify_admins(f"The welcome email for {client_name} was not sent",
                      escape_html(reason) + "<br>Open the shop and use Send Welcome Email to try again.",
                      "SaaS Client", client_name)
        frappe.db.commit()
        return {"error": reason, "log": log.name if log else None}


@frappe.whitelist(methods=["POST"])
def resend(client: str):
    """Send the welcome again, with a fresh set-password link (platform admins only)."""
    from pos_control.api import _admin

    _admin()
    frappe.get_doc("SaaS Client", client).check_permission("write")
    return send(client)
