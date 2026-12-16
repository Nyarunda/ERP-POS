import frappe
from frappe import _
from frappe.model.document import Document


class SaaSPlan(Document):
    def validate(self):
        if (self.monthly_price or 0) < 0 or (self.max_tills or 0) < 0:
            frappe.throw(_("Price and tills cannot be negative"), frappe.ValidationError)

    def on_update(self):
        # shops on this plan get the new till limit on their sites
        before = self.get_doc_before_save()
        if before and before.max_tills != self.max_tills:
            for client in frappe.get_all("SaaS Subscription", filters={"plan": self.name, "status": ("!=", "Cancelled")},
                                         pluck="client"):
                frappe.enqueue("pos_control.plans.after_plan_change", client=client, enqueue_after_commit=True)
