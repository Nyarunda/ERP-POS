import re

import frappe
from frappe import _
from frappe.model.document import Document

from pos_control import policy

COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


class ControlSettings(Document):
    def validate(self):
        if self.platform_domain:
            self.platform_domain = self.platform_domain.strip().lower().rstrip(".")
            if not policy.is_hostname(self.platform_domain):
                frappe.throw(f"{self.platform_domain} is not a domain name", frappe.ValidationError)
        self.validate_platform_domains()
        if (self.default_trial_days or 0) < 0:
            frappe.throw(_("Trial days cannot be negative"), frappe.ValidationError)
        for field in ("brand_color", "accent_color"):
            if self.get(field) and not COLOUR.fullmatch(self.get(field)):
                frappe.throw(_("Colours must be written like #1b3a6b"), frappe.ValidationError)

    def validate_platform_domains(self):
        seen = set()
        for row in self.get("platform_domains") or []:
            row.domain = (row.domain or "").strip().lower().rstrip(".")
            if not policy.is_hostname(row.domain) or "." not in row.domain:
                frappe.throw(f"Row {row.idx}: {row.domain or 'blank'} is not a domain name", frappe.ValidationError)
            if row.domain in seen:
                frappe.throw(f"{row.domain} is listed twice", frappe.ValidationError)
            seen.add(row.domain)
        rows = self.get("platform_domains") or []
        if not rows:
            return
        defaults = [r for r in rows if r.is_default]
        if len(defaults) > 1:
            frappe.throw(_("Only one platform domain can be the Default"), frappe.ValidationError)
        if not defaults:
            frappe.throw(_("Tick Default on one platform domain"), frappe.ValidationError)
        if not defaults[0].enabled:
            frappe.throw(f"The Default domain ({defaults[0].domain}) must be offered for new shops", frappe.ValidationError)
        self.platform_domain = defaults[0].domain  # the single field stays in step with the Default

    def on_update(self):
        frappe.clear_document_cache("Control Settings", "Control Settings")
