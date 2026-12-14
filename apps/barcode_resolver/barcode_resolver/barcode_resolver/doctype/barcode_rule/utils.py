"""POSNext looks for an app called `barcode_resolver` and calls
`resolve_barcode(barcode, rules)` from this module. We answer using the label
formats configured in Supermarket KE (Supermarket POS Settings), so one set of
rules serves the built-in POS and POSNext alike."""

from enum import Enum

import frappe

from supermarket_ke.scale import _find_item
from supermarket_ke.scale_parser import ScaleBarcodeError, parse_scale_barcode


class BarcodeTypes(Enum):
	WEIGHTED = "Weighted"
	PRICED = "Priced"


def resolve_barcode(barcode, barcode_rules=None):
	"""Return {item_barcode, barcode_type, qty|price, uom} or None.

	`barcode_rules` (POSNext's per-profile rule names) is accepted for
	compatibility; when given, only Supermarket KE rules whose prefix is listed
	are used."""
	barcode = (barcode or "").strip()
	if not barcode or frappe.db.exists("Item Barcode", {"barcode": barcode}):
		return None  # exact barcodes are handled by POSNext itself

	settings = frappe.get_cached_doc("Supermarket POS Settings")
	if not settings.enable_scale_barcodes:
		return None
	rules = settings.scale_rules
	if barcode_rules:
		wanted = {str(r).strip() for r in barcode_rules}
		rules = [r for r in rules if r.prefix in wanted]

	try:
		parsed = parse_scale_barcode(barcode, rules, bool(settings.validate_check_digit))
	except ScaleBarcodeError as e:
		frappe.throw(str(e), title="Scale label")
	if not parsed:
		return None

	item_code = _find_item(parsed["plu"], parsed["plu_stripped"])
	if not item_code:
		frappe.throw(f"No item has Scale PLU {parsed['plu_stripped']}", title="Unknown scale item")

	stock_uom = frappe.get_cached_value("Item", item_code, "stock_uom")
	result = {"item_barcode": item_code, "item_code": item_code, "uom": stock_uom}
	if parsed["value_type"] == "Price":
		result.update(barcode_type=BarcodeTypes.PRICED.value, price=parsed["value"])
	else:
		result.update(barcode_type=BarcodeTypes.WEIGHTED.value, qty=round(parsed["value"], 3))
	return result
