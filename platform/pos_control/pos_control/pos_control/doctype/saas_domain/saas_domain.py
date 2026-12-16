import frappe
from frappe import _
from frappe.model.document import Document



class SaaSDomain(Document):
    def validate(self):
        before = self.get_doc_before_save()
        if before:
            if self.client != before.client or self.hostname != before.hostname:
                frappe.throw(_("Domain client and hostname cannot be reassigned"), frappe.ValidationError)
            if self.status != before.status or self.verified_on != before.verified_on:
                frappe.throw(_("Domain verification status is managed by the verification API"), frappe.PermissionError)
        elif self.status not in ("Pending Verification", "Verified"):
            frappe.throw(_("A new domain cannot start active"), frappe.ValidationError)
        elif self.status == "Verified":
            client = frappe.get_doc("SaaS Client", self.client)
            from pos_control.api import known_domains

            own = {f"{client.slug}.{base}" for base in known_domains()}
            if self.domain_type != "Platform Subdomain" or self.hostname not in own:
                frappe.throw(_("Custom domains require DNS verification"), frappe.PermissionError)
