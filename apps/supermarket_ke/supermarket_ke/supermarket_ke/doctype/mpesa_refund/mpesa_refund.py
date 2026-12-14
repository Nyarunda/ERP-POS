import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


class MpesaRefund(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if self.status == "Refunded" and (not before or before.status != "Refunded"):
			if not self.refund_method:
				frappe.throw(_("Choose how the money was refunded"))
			self.refunded_by = frappe.session.user
			self.refunded_on = now_datetime()
		if before and before.status == "Refunded" and self.status != "Refunded":
			frappe.only_for(("System Manager", "Accounts Manager"))
