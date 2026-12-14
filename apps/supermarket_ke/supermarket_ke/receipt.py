"""Helpers for the 80 mm receipt print format."""

import json

import frappe
from frappe.utils import cint, flt, fmt_money

ETIMS_BANDS = [
	# kenya_compliance tax bands: field suffix, label
	("b", "VAT 16%"),
	("e", "VAT 8%"),
	("c", "Zero-rated 0%"),
	("a", "Exempt"),
	("d", "Non-VAT"),
]


def format_qty(qty, uom=None):
	qty = flt(qty)
	text = str(int(qty)) if qty == int(qty) else f"{qty:.3f}".rstrip("0").rstrip(".")
	return f"{text} {uom}" if uom and qty != int(qty) else text


def _money(value, currency):
	return fmt_money(flt(value, 2), precision=2, currency=currency)


def vat_summary(doc):
	"""VAT analysis by rate: list of {label, taxable, vat} (already formatted).

	Uses the figures signed by eTIMS when present; otherwise works them out from item tax rates.
	"""
	currency = doc.get("currency") or "KES"

	if cint(doc.get("custom_successfully_submitted")):
		rows = []
		for suffix, label in ETIMS_BANDS:
			taxable = flt(doc.get(f"custom_taxbl_amount_{suffix}"))
			vat = flt(doc.get(f"custom_tax_{suffix}"))
			if taxable or vat:
				rows.append({"label": label, "taxable": _money(taxable, currency), "vat": _money(vat, currency)})
		if rows:
			return rows

	tax_rates = {t.account_head: flt(t.rate) for t in doc.get("taxes") or [] if t.charge_type == "On Net Total"}
	default_rate = sum(tax_rates.values())
	groups = {}
	for item in doc.get("items") or []:
		rate = default_rate
		if item.get("item_tax_rate"):
			try:
				item_rates = json.loads(item.item_tax_rate) or {}
			except ValueError:
				item_rates = {}
			matched = {k: flt(v) for k, v in item_rates.items() if k in tax_rates}
			if matched:
				rate = sum(matched.values())
		template = (item.get("item_tax_template") or "").lower()
		if rate == 0:
			label = "Exempt" if "exempt" in template else "Zero-rated 0%"
		else:
			label = f"VAT {rate:g}%"
		g = groups.setdefault(label, {"label": label, "rate": rate, "taxable": 0.0, "vat": 0.0})
		g["taxable"] += flt(item.net_amount)
		g["vat"] += flt(item.net_amount) * rate / 100

	out = sorted(groups.values(), key=lambda g: -g["rate"])
	return [
		{"label": g["label"], "taxable": _money(g["taxable"], currency), "vat": _money(g["vat"], currency)} for g in out
	]
