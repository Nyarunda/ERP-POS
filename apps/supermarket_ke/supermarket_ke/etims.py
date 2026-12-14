import frappe
from frappe import _
from frappe.utils import cint


@frappe.whitelist()
def etims_status(doctype, name):
	"""Has kenya_compliance finished signing this invoice with KRA?"""
	if doctype not in ("Sales Invoice", "POS Invoice"):
		frappe.throw(_("Unsupported document type"))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	meta = frappe.get_meta(doctype)
	if not meta.has_field("custom_successfully_submitted"):
		return {"applicable": 0}
	values = frappe.db.get_value(
		doctype, name, ["custom_successfully_submitted", "custom_defer_etims_submission"], as_dict=True
	)
	if not values:
		return {"applicable": 0}
	settings = frappe.get_cached_doc("Supermarket POS Settings")
	return {
		"applicable": int(doctype == "Sales Invoice" and not cint(values.custom_defer_etims_submission)),
		"submitted": cint(values.custom_successfully_submitted),
		"wait": cint(settings.wait_for_etims),
		"wait_seconds": cint(settings.etims_wait_seconds) or 8,
	}
