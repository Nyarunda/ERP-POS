"""Emails to a shop's contact and the platform's brand (first release: welcome and status changes only).

The billing release adds invoice, payment and reminder emails, and SMS. Emails go through Frappe's email queue with
the admin site's default outgoing Email Account; a failure never undoes the action that sent it.
"""

from __future__ import annotations

import frappe
from frappe.utils import cint, escape_html

# Control Settings switch for each event
EVENTS = {"Welcome": "notify_welcome", "Status": "notify_status"}
# Addresses that never get mail: test and example domains (demo data, automated tests)
RESERVED = (".test", ".example", ".invalid", ".localhost", "@example.com", "@example.org", "@example.net")


def reserved(address) -> bool:
    return (address or "").strip().lower().endswith(RESERVED)


def _settings():
    return frappe.get_cached_doc("Control Settings")


def brand():
    s = _settings()
    return frappe._dict(
        name=(s.get("brand_name") or "ERP-POS").strip(),
        tagline=(s.get("brand_tagline") or "Supermarket POS for Kenya").strip(),
        email=(s.get("support_email") or "").strip(),
        phone=(s.get("support_phone") or "").strip(),
        color=s.get("brand_color") or "#0f766e",
        accent=s.get("accent_color") or "#f59e0b",
    )


def wanted(event: str) -> bool:
    field = EVENTS.get(event)
    value = _settings().get(field) if field else 1
    return bool(cint(1 if value is None else value))


def link(url: str, label: str | None = None) -> str:
    return f'<a href="{escape_html(url)}">{escape_html(label or url)}</a>'


def _contact() -> str:
    b = brand()
    ways = " or ".join(x for x in (b.email and link(f"mailto:{b.email}", b.email), b.phone and escape_html(b.phone)) if x)
    return f"Questions? Contact {escape_html(b.name)}" + (f" at {ways}." if ways else ".")


def email_html(title, intro, rows=(), button=None, blocks=(), note=None) -> str:
    """A plain, mobile-friendly email: title, intro, a table of facts, one button, sections, a small note."""
    b = brand()
    table = "".join(
        f'<tr><td style="padding:6px 12px 6px 0;color:#6b7280;white-space:nowrap">{escape_html(k)}</td>'
        f'<td style="padding:6px 0"><b>{v if str(v).startswith("<a ") else escape_html(str(v))}</b></td></tr>'
        for k, v in rows
    )
    btn = (
        f'<p style="margin:24px 0"><a href="{escape_html(button[1])}" style="background:{b.color};color:#fff;'
        f'padding:12px 20px;border-radius:6px;text-decoration:none;font-weight:600">{escape_html(button[0])}</a></p>'
        if button
        else ""
    )
    sections = "".join(
        f'<h3 style="margin:20px 0 6px;font-size:15px">{escape_html(h)}</h3><div>{body}</div>' for h, body in blocks if body
    )
    return f"""<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#111827;max-width:560px">
<div style="border-top:4px solid {b.color};padding-top:12px;font-weight:700;font-size:18px">{escape_html(b.name)}</div>
<h2 style="font-size:20px;margin:16px 0 8px">{escape_html(title)}</h2>
<p>{intro}</p><table style="border-collapse:collapse;margin:12px 0">{table}</table>{btn}{sections}
<p style="color:#6b7280;font-size:12px;margin-top:24px">{note or _contact()}</p></div>"""


def send(client, subject, message, now=False):
    """Email the shop's contact (admin email). Returns the address, or None when the shop has none (or a test
    address)."""
    to = frappe.db.get_value("SaaS Client", client, "admin_email")
    if not to or reserved(to):
        return None
    b = brand()
    frappe.sendmail(recipients=[to], subject=subject, message=message, reply_to=b.email or None,
                    reference_doctype="SaaS Client", reference_name=client, now=now)
    return to


def status_changed(client, status, reason=None):
    """Tell the shop its service was suspended or restored. Never raises."""
    if not wanted("Status"):
        return None
    try:
        name = frappe.db.get_value("SaaS Client", client, "company_name") or client
        b = brand()
        if status == "Suspended":
            subject = f"{name}: your {b.name} service is suspended"
            body = email_html("Service suspended", f"The {b.name} service for <b>{escape_html(name)}</b> is suspended.",
                              [("Reason", reason)] if reason else ())
        else:
            subject = f"{name}: your {b.name} service is back"
            body = email_html("Service restored", f"The {b.name} service for <b>{escape_html(name)}</b> is running again.")
        return send(client, subject, body)
    except Exception:
        frappe.log_error(title=f"Could not email {client} about its status")
        return None
