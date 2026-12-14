import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from supermarket_ke.scale_parser import ScaleBarcodeError, parse_scale_barcode, qty_from_price


def _settings():
	return frappe.get_cached_doc("Supermarket POS Settings")


@frappe.whitelist()
def get_scale_config():
	"""Light config the POS needs to recognise scale barcodes client-side."""
	s = _settings()
	if not s.enable_scale_barcodes:
		return {"enabled": 0, "rules": []}
	return {
		"enabled": 1,
		"rules": [
			{"prefix": r.prefix, "total_length": r.total_length or 13}
			for r in s.scale_rules
			if r.enabled
		],
	}


def _find_item(plu: str, plu_stripped: str):
	candidates = list(dict.fromkeys([plu, plu_stripped]))
	for value in candidates:
		item = frappe.db.get_value("Item", {"scale_plu": value, "disabled": 0}, "name")
		if item:
			return item
	for value in candidates:
		if frappe.db.exists("Item", {"name": value, "disabled": 0}):
			return value
	for value in candidates:
		item = frappe.db.get_value("Item Barcode", {"barcode": value}, "parent")
		if item and not frappe.db.get_value("Item", item, "disabled"):
			return item
	return None


def _price_list_rate(item_code: str, price_list: str, uom: str) -> float:
	today = getdate(nowdate())
	rows = frappe.db.sql(
		"""
		select price_list_rate, ifnull(uom, '') as uom
		from `tabItem Price`
		where item_code = %(item)s and price_list = %(pl)s
			and ifnull(uom, '') in ('', %(uom)s)
			and ifnull(customer, '') = ''
			and (valid_from is null or valid_from <= %(today)s)
			and (valid_upto is null or valid_upto >= %(today)s)
		order by (ifnull(uom, '') = %(uom)s) desc, valid_from desc
		limit 1
		""",
		{"item": item_code, "pl": price_list, "uom": uom, "today": today},
		as_dict=True,
	)
	return flt(rows[0].price_list_rate) if rows else 0.0


@frappe.whitelist()
def resolve_scale_barcode(barcode, pos_profile=None, price_list=None):
	"""Turn a scanned label into {item_code, qty, rate, uom}.

	An exact Item Barcode match always wins, so normal in-store codes that
	happen to start with 2x keep working.
	"""
	barcode = (barcode or "").strip()
	if not barcode:
		return {"matched": False}

	if not price_list and pos_profile:
		price_list = frappe.db.get_value("POS Profile", pos_profile, "selling_price_list")
	if not price_list:
		frappe.throw(_("No selling price list on the POS Profile"))

	exact = frappe.db.get_value("Item Barcode", {"barcode": barcode}, ["parent", "uom"], as_dict=True)
	if exact:
		item = frappe.get_cached_value("Item", exact.parent, ["item_name", "stock_uom"], as_dict=True)
		uom = exact.uom or item.stock_uom
		return {
			"matched": True,
			"plain": True,
			"item_code": exact.parent,
			"item_name": item.item_name,
			"uom": uom,
			"stock_uom": item.stock_uom,
			"rate": _price_list_rate(exact.parent, price_list, uom),
		}

	s = _settings()
	if not s.enable_scale_barcodes:
		return {"matched": False}

	try:
		parsed = parse_scale_barcode(barcode, s.scale_rules, bool(s.validate_check_digit))
	except ScaleBarcodeError as e:
		frappe.throw(_(str(e)), title=_("Scale label"))
	if not parsed:
		return {"matched": False}

	item_code = _find_item(parsed["plu"], parsed["plu_stripped"])
	if not item_code:
		frappe.throw(
			_("No item has Scale PLU {0}. Set it on the item (Item > Scale PLU).").format(parsed["plu_stripped"]),
			title=_("Unknown scale item"),
		)

	item = frappe.get_cached_value("Item", item_code, ["item_name", "stock_uom", "is_sales_item"], as_dict=True)
	if not item.is_sales_item:
		frappe.throw(_("{0} is not a sales item").format(item_code))

	rate = _price_list_rate(item_code, price_list, item.stock_uom)
	if not rate:
		frappe.throw(_("{0} has no price in {1}").format(item.item_name, price_list), title=_("Missing price"))

	try:
		if parsed["value_type"] == "Price":
			qty = qty_from_price(parsed["value"], rate)
		else:
			qty = round(parsed["value"], 3)
	except ScaleBarcodeError as e:
		frappe.throw(_(str(e)))

	if qty <= 0:
		frappe.throw(_("The label shows zero weight - please reweigh"), title=_("Scale label"))

	return {
		"matched": True,
		"plain": False,
		"item_code": item_code,
		"item_name": item.item_name,
		"qty": qty,
		"uom": item.stock_uom,
		"stock_uom": item.stock_uom,
		"rate": rate,
		"value_type": parsed["value_type"],
		"label_value": parsed["value"],
	}
