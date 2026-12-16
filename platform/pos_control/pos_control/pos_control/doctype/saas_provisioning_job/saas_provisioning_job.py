import frappe
from frappe import _
from frappe.model.document import Document


class SaaSProvisioningJob(Document):
    def validate(self):
        before = self.get_doc_before_save()
        if before:
            protected = ("client", "action", "idempotency_key", "status", "attempts")
            if any(self.get(key) != before.get(key) for key in protected):
                frappe.throw(_("Job details and status are managed by the provisioning API"), frappe.PermissionError)
            return
        if self.status != "Queued" or self.action != "Create Site":
            frappe.throw(_("Provisioning jobs must be queued using Create Site"), frappe.PermissionError)
