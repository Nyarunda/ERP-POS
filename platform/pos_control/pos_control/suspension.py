"""Suspending a shop stops its site; resuming starts it again.

On the shop's site (this bench): `pos_suspended` makes every request answer "service suspended"
(supermarket_ke.suspension.check), including the till, and `pause_scheduler` stops its scheduled jobs. Resume
clears both. The Control Center only records the new status once the site has really changed.
"""

import frappe

from pos_control import provisioner, sites


def _set(site, key, value, parse=False):
    provisioner._frappe_cli("--site", site, "set-config", *(["-p"] if parse else []), key, value, timeout=120)


def site_of(client):
    """The shop's site on this bench, or None when it has none (yet). A site elsewhere cannot be switched here."""
    site = frappe.db.get_value("SaaS Client", client, "canonical_site")
    if not site:
        return None
    if not provisioner._site_dir_exists(site):
        frappe.throw(f"{site} is not on this server, so it cannot be suspended or resumed from here", frappe.ValidationError)
    return site


def details(client, reason=None):
    """What the suspended page shows: the shop, why, and how to reach the platform.
    Plain strings only (stored in the site's site_config.json). The billing release adds what is owed and how to pay."""
    from frappe.utils import formatdate, nowdate

    from pos_control.communications import brand

    b = brand()
    shop = frappe.db.get_value("SaaS Client", client, "company_name") or client
    out = {"company": shop, "brand": b.name, "color": b.color, "accent": b.accent, "email": b.email, "phone": b.phone,
           "reason": (reason or "").strip()[:300], "since": formatdate(nowdate()), "how_to_pay": ""}
    return {k: str(v or "") for k, v in out.items()}


def apply(client, suspend, reason=None):
    """Make the shop's site match: suspended (blocked, scheduler paused) or running. Returns the site, if any."""
    site = site_of(client)
    if not site:
        return None
    if suspend:
        info = details(client, reason)
        _set(site, "pos_suspension", repr(info), parse=True)  # what the page shows
        _set(site, "pos_suspended_message",
             f"{info['company']}'s {info['brand']} service is suspended. Contact {info['brand']} to restore it.")
        _set(site, "pos_support_email", info["email"])
        _set(site, "pause_scheduler", "1", parse=True)
        _set(site, "pos_suspended", "1", parse=True)  # last: the block starts once everything else is in place
    else:
        _set(site, "pos_suspended", "0", parse=True)  # first: the shop is back as soon as possible
        _set(site, "pause_scheduler", "0", parse=True)
    conf = sites.site_config(site)
    if bool(conf.get("pos_suspended")) != bool(suspend):
        frappe.throw(f"{site} did not take the change: pos_suspended is {conf.get('pos_suspended')!r}", frappe.ValidationError)
    return site


def is_blocked(client):
    """Whether the shop's site is blocked right now (for the shop's form)."""
    site = frappe.db.get_value("SaaS Client", client, "canonical_site")
    if not site or not provisioner._site_dir_exists(site):
        return None
    return bool(sites.site_config(site).get("pos_suspended"))
