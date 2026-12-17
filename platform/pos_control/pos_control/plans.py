"""A shop's plan on its own site: how many tills it may have, and whose service it is.

Written into the shop site's site_config.json with Frappe's `set-config` (keys read by supermarket_ke.plan_limits):

    ske_plan            the plan's name
    ske_max_tills       enabled tills (POS Profiles) allowed; 0 = no limit
    ske_brand           the platform's name, for messages ("Contact ERP-POS to upgrade")
    ske_support_email   where to ask

Applied when the site is built and whenever the shop's subscription changes plan.
"""

import frappe
from frappe.utils import cint

from pos_control import provisioner


def values(client) -> dict:
    from pos_control.communications import brand

    sub = frappe.db.get_value("SaaS Client", client, "subscription")
    plan = frappe.db.get_value("SaaS Subscription", sub, "plan") if sub else None
    b = brand()
    return {
        "ske_plan": plan or "",
        "ske_max_tills": cint(frappe.db.get_value("SaaS Plan", plan, "max_tills")) if plan else 0,
        "ske_brand": b.name,
        "ske_support_email": b.email,
    }


def apply(site, client) -> dict:
    """Write the plan's values into the site's config (as the bench's user, with Frappe's own CLI)."""
    out = values(client)
    for key, value in out.items():
        if isinstance(value, int):
            provisioner._frappe_cli("--site", site, "set-config", "-p", key, str(value), timeout=120)
        else:
            provisioner._frappe_cli("--site", site, "set-config", key, value, timeout=120)
    return out


def after_plan_change(client):
    """Called when a shop's subscription changes plan: update its site, if it has one on this bench."""
    site = frappe.db.get_value("SaaS Client", client, "canonical_site")
    if not site or not provisioner.enabled() or not provisioner._site_dir_exists(site):
        return None
    try:
        return apply(site, client)
    except Exception:
        frappe.log_error(title=f"Could not update the plan on {site}")
        from pos_control.alerts import notify_admins

        notify_admins(f"The plan for {client} was not applied to its site",
                      "Open the shop and use Apply Plan to Site to try again.", "SaaS Client", client)
        return None


@frappe.whitelist(methods=["POST"])
def apply_now(client: str):
    """Apply Plan to Site (platform admins)."""
    from pos_control.api import _admin

    _admin()
    site = frappe.db.get_value("SaaS Client", client, "canonical_site")
    if not site:
        frappe.throw("This shop has no site yet", frappe.ValidationError)
    return apply(site, client)
