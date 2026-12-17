import frappe
from frappe.model.document import Document


class MpesaCallbackLog(Document):
	pass


@frappe.whitelist(methods=["POST"])
def retry(name: str):
	"""Retry Now (System Manager / Accounts Manager)."""
	frappe.has_permission("Mpesa Callback Log", "read", doc=name, throw=True)
	if not (set(frappe.get_roles()) & {"System Manager", "Accounts Manager"}):
		frappe.throw("Not permitted", frappe.PermissionError)
	from supermarket_ke.till.callbacks import handle

	return handle(name, commit=True)
