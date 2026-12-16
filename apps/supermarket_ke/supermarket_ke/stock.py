"""Stock information for the till (POSNext item list)."""

import frappe
from frappe import _
from frappe.utils import flt

from supermarket_ke.till.pos import _require_pos_user

DEFAULT_LOW_STOCK_LEVEL = 10


@frappe.whitelist()
def get_low_stock_levels(pos_profile: str) -> dict:
	"""Low-stock thresholds for the till: each item's ERPNext reorder level for the profile's
	warehouse, and a default for items without one (Supermarket POS Settings)."""
	_require_pos_user()
	if not pos_profile or not frappe.db.exists("POS Profile", pos_profile):
		frappe.throw(_("POS Profile {0} not found").format(pos_profile))
	frappe.has_permission("POS Profile", "read", doc=pos_profile, throw=True)

	warehouse = frappe.db.get_value("POS Profile", pos_profile, "warehouse")
	# a Single's unset Float reads as 0, so look for the stored value itself: unset = 10, an explicit 0 stays 0
	stored = frappe.db.sql(
		"select value from `tabSingles` where doctype = %s and field = %s",
		("Supermarket POS Settings", "low_stock_level"),
	)
	stored = stored[0][0] if stored else None
	default = DEFAULT_LOW_STOCK_LEVEL if stored in (None, "") else flt(stored)

	levels = {}
	if warehouse:
		# read-only reorder levels for this warehouse; the caller's right to sell was checked above
		for row in frappe.get_all(
			"Item Reorder",
			filters={"parenttype": "Item", "warehouse": warehouse},
			fields=["parent", "warehouse_reorder_level"],
			ignore_permissions=True,
		):
			if row.warehouse_reorder_level is not None:
				levels[row.parent] = flt(row.warehouse_reorder_level)
	return {"default": default, "levels": levels, "warehouse": warehouse}
