"""Shop addresses: which names the server serves, and the HTTPS certificate check.

First release: a shop's address is `<slug>.<platform domain>` and its site folder has that same name, so nginx (which
picks the site from the Host header) serves it with no per-shop configuration. A shop's own domain
(`pos.mamamboga.co.ke`) comes in a later release.

HTTPS: Caddy issues each certificate on the first visit ("on-demand TLS"), but only after asking `tls_allowed` whether
the name is ours to serve: the admin site, or a shop that is Active or Suspended (a suspended shop still needs HTTPS to
show its "service suspended" page). Anything else gets no certificate, so nobody can make the server request
certificates for random names.
"""

from __future__ import annotations

import frappe
from werkzeug.wrappers import Response

SERVED = ("Active", "Suspended")


def refresh():
    """Kept for the provisioner's call: nothing to route while every shop's site is named after its address."""
    return None


def try_activate(name) -> bool:
    """A shop's address on another platform domain than its site folder needs routing: not offered yet."""
    return False


def public_host(client) -> str | None:
    """Where people should go: the shop's site address."""
    return frappe.db.get_value("SaaS Client", client, "canonical_site")


def allowed(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host == frappe.local.site:  # the admin site itself
        return True
    status = frappe.db.get_value("SaaS Client", {"canonical_site": host}, "status")
    if status in SERVED:
        return True
    # an address claimed for a served shop (the same name in the usual case)
    client = frappe.db.get_value("SaaS Domain", {"hostname": host, "status": ("in", ("Verified", "Active"))}, "client")
    return bool(client and frappe.db.get_value("SaaS Client", client, "status") in SERVED)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def tls_allowed(domain: str | None = None):
    """Caddy's on-demand TLS "ask" endpoint: 200 when a certificate may be issued for `domain`, else 404.

    Answers only yes/no about a name, so it is safe for guests; Caddy calls it from inside the server's network."""
    ok = allowed(domain or frappe.form_dict.get("domain") or "")
    return Response("ok" if ok else "unknown", status=200 if ok else 404, mimetype="text/plain")
