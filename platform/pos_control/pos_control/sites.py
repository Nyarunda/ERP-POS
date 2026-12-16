"""Shop sites on this bench: their settings as Frappe reads them, and linking a site that was made by hand.

The first shops (for example the one already running ERP-POS before the Control Center existed)
have a site that was not built by the provisioner. "Link Existing Site" gives such a shop that site instead of
building a new one, held to the same rules: approved, commercially eligible, allowed environment, and the site must
answer with ERP-POS installed.
"""

from __future__ import annotations

import json
import os
import re

import frappe
from frappe import _

SITE_NAME = re.compile(r"^[a-z0-9][a-z0-9.-]{0,252}$")


def site_dir(site):
    from pos_control import provisioner

    return os.path.join(provisioner._bench(), "sites", site)


def site_config(site):
    """The site's site_config.json over the bench's common one, as Frappe merges them."""
    folder = site_dir(site)
    conf = {}
    for path in (os.path.join(os.path.dirname(folder), "common_site_config.json"), os.path.join(folder, "site_config.json")):
        try:
            with open(path) as f:  # nosemgrep  (reviewed: fixed paths under the bench, a site folder or /etc, never from a request)
                conf.update(json.load(f))
        except (OSError, ValueError):
            pass
    return conf


def _bench_sites():
    sites = os.path.dirname(site_dir("x"))
    return sorted(name for name in os.listdir(sites) if SITE_NAME.fullmatch(name)
                  and os.path.isfile(os.path.join(sites, name, "site_config.json")))


def _has_app(site) -> bool:
    """Whether the site has ERP-POS installed (asked of the site itself)."""
    from pos_control import provisioner

    try:
        listed = provisioner._frappe_cli("--site", site, "list-apps", timeout=120)
    except provisioner.ProvisioningError:
        return False
    return "supermarket_ke" in {line.split()[0] for line in listed.splitlines() if line.strip()}


@frappe.whitelist(methods=["GET"])
def unlinked_sites():
    """Sites on this bench that no shop uses yet, other than this admin site."""
    from pos_control.api import _admin

    _admin()
    taken = set(frappe.get_all("SaaS Client", filters={"canonical_site": ("is", "set")}, pluck="canonical_site"))
    return [s for s in _bench_sites() if s != frappe.local.site and s not in taken]


@frappe.whitelist(methods=["POST"])
def link_existing_site(client: str, site: str):
    """Give an approved, eligible shop a site that already exists on this bench instead of building one."""
    from pos_control import onboarding, provisioner
    from pos_control.api import _admin

    _admin()
    doc = frappe.get_doc("SaaS Client", client, for_update=True)
    doc.check_permission("write")
    if doc.canonical_site:
        frappe.throw(f"This shop already has the site {doc.canonical_site}", frappe.ValidationError)
    if doc.status not in ("Approved", "Failed"):
        frappe.throw(_("Only an approved shop without a site can be linked to one"), frappe.ValidationError)
    refused = onboarding.problems(doc, lock=True, environment=True)
    if refused:
        frappe.throw(_("Cannot link this shop: {0}").format("; ".join(refused)), frappe.ValidationError)
    if site not in unlinked_sites():
        frappe.throw(f"{site} is not a site on this bench that is free to link", frappe.ValidationError)
    if not _has_app(site):
        frappe.throw(f"{site} does not have ERP-POS installed", frappe.ValidationError)
    try:
        provisioner.check_ready(site)  # answers on its own database, with every required app
    except provisioner.ProvisioningError as e:
        frappe.throw(str(e), frappe.ValidationError)
    doc.update({"status": "Active", "canonical_site": site, "database_name": site_config(site).get("db_name")})
    doc.flags.link_existing_site = True
    doc.flags.ignore_permissions = True
    doc.save()
    doc.add_comment("Info", f"Linked to the existing site {site} by {frappe.session.user}. Its Administrator password is "
                            "not known here.")
    from pos_control import domains

    domains.refresh()
    return {"client": doc.name, "site": site, "status": doc.status}
