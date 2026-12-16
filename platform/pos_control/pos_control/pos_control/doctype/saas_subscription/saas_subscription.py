import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from pos_control import policy


class SaaSSubscription(Document):
    def validate(self):
        from pos_control.onboarding import EXCEPTION_FIELDS, guard_fields

        guard_fields(self, EXCEPTION_FIELDS)
        if self.ends_on and getdate(self.ends_on) < getdate(self.starts_on):
            frappe.throw(_("Ends On cannot be before Starts On"), frappe.ValidationError)
        old = None if self.is_new() else self.get_doc_before_save()
        if old and not policy.can_move(policy.SUBSCRIPTION_TRANSITIONS, old.status, self.status):
            frappe.throw(f"A subscription cannot move from {old.status} to {self.status}", frappe.ValidationError)

    def on_update(self):
        link_to_company(self)
        before = self.get_doc_before_save()
        if before and before.plan != self.plan:
            # the shop's site gets the new plan's till limit (a few seconds of CLI work: not in this request)
            frappe.enqueue("pos_control.plans.after_plan_change", client=self.client, enqueue_after_commit=True)


def link_to_company(sub):
    """The shop's form, list and dashboards read its current subscription from SaaS Client.subscription: point it at
    this one when the shop has none, or only a cancelled one (a newer live subscription replaces it)."""
    if sub.status == "Cancelled":
        return
    current = frappe.db.get_value("SaaS Client", sub.client, "subscription")
    if current == sub.name:
        return
    if not current or frappe.db.get_value("SaaS Subscription", current, "status") in (None, "Cancelled"):
        frappe.db.set_value("SaaS Client", sub.client, "subscription", sub.name, update_modified=False)
