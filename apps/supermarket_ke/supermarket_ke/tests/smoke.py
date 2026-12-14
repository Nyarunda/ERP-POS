"""End-to-end smoke test on a site that has the demo data (supermarket_ke.demo.setup).

	bench --site <site> execute supermarket_ke.tests.smoke.run

Everything it creates is rolled back at the end, so it can be run as often as you like.
It exits with an error (non-zero) on the first failed check.
"""

import json

import frappe
from frappe.utils import add_to_date, flt, now_datetime

from supermarket_ke import demo

RESULTS = []


def check(name, condition, detail=""):
	RESULTS.append((name, bool(condition)))
	print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not condition else ""))
	if not condition:
		raise AssertionError(f"{name}: {detail}")


def expect_error(name, fn, text):
	try:
		fn()
	except frappe.ValidationError as e:
		check(name, text in str(e), str(e)[:120])
		return
	finally:
		frappe.clear_messages()
	check(name, False, "no error raised")


def with_check_digit(code12):
	total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(code12))
	return code12 + str((10 - total % 10) % 10)


def _sale(items, payments, mpesa_codes=None):
	"""A POS Sales Invoice built the way POSNext sends it (codes on the M-Pesa payment row)."""
	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": demo.COMPANY,
			"customer": "Walk-In Customer",
			"is_pos": 1,
			"pos_profile": demo.PROFILE,
			"update_stock": 0,
			# test our features, not the shop's promotions or rounding settings
			"ignore_pricing_rule": 1,
			"disable_rounded_total": 1,
			"items": [{"item_code": code, "qty": qty} for code, qty in items],
		}
	)
	si.set_missing_values()
	# set_missing_values() copies ignore_pricing_rule from the POS Profile and applies the
	# shop's promotions to the lines; undo both so totals depend only on the price list
	si.ignore_pricing_rule = 1
	for item in si.items:
		if item.get("pricing_rules") or item.get("discount_percentage") or item.get("discount_amount"):
			item.pricing_rules = ""
			item.discount_percentage = 0
			item.discount_amount = 0
			item.rate = item.price_list_rate
	amounts = dict(payments)
	for p in si.payments:
		p.amount = amounts.get(p.mode_of_payment, 0)
		if p.mode_of_payment == "M-Pesa" and mpesa_codes:
			p.mpesa_receipts = mpesa_codes
	si.insert(ignore_permissions=True)
	return si


def _steps():
	from supermarket_ke.scale import resolve_scale_barcode
	from supermarket_ke.till.callbacks import ip_allowed, record_payment

	from supermarket_ke.scale import _price_list_rate

	price_list = frappe.db.get_value("POS Profile", demo.PROFILE, "selling_price_list")
	rate = _price_list_rate("MINCE", price_list, "Kg")
	label_qty = flt(450 / rate, 3) if rate else 0  # a KES 450 label at this site's price

	print("Scale labels")
	r = resolve_scale_barcode(with_check_digit("210012300735"), pos_profile=demo.PROFILE)
	check("weight label 0.735 kg tomatoes", r.get("item_code") == "TOMATO" and r.get("qty") == 0.735, r)
	r = resolve_scale_barcode(with_check_digit("220004500450"), pos_profile=demo.PROFILE)
	check(f"price label KES 450 -> {label_qty:g} kg mince", r.get("item_code") == "MINCE" and r.get("qty") == label_qty, r)
	bad = with_check_digit("210012300735")
	bad = bad[:-1] + str((int(bad[-1]) + 1) % 10)
	expect_error("damaged label rejected", lambda: resolve_scale_barcode(bad, pos_profile=demo.PROFILE), "Check digit")
	if "pos_next" in frappe.get_installed_apps() and "barcode_resolver" in frappe.get_installed_apps():
		from pos_next.api.items import search_by_barcode

		r = search_by_barcode(with_check_digit("220004500450"), demo.PROFILE)
		check("POSNext reads the price label",
			  r.get("item_code") == "MINCE" and abs(flt(r.get("resolved_qty")) - label_qty) < 0.0005,
			  {k: r.get(k) for k in ("item_code", "resolved_qty", "resolved_barcode_type")})

	print("M-Pesa till")
	till = frappe.get_doc("Mpesa Till", demo.TILL)
	total = flt(0.75 * rate, 2)  # what 0.75 kg of mince costs on this site
	vat = flt(total * 16 / 116, 2)
	cash = flt(total - 200, 2)
	check("mince has a price", rate > 0, f"no price for MINCE in {price_list}")
	active_rules = frappe.get_all("Pricing Rule", filters={"disable": 0, "selling": 1}, pluck="name")
	if active_rules or rate != 600:
		print(f"  note: mince is KES {rate:g}/kg here; {len(active_rules)} active pricing rule(s) are ignored by this test")
	code1 = record_payment(till, "SMK0000450", total, now_datetime(), "C2B", customer_name="SMOKE ONE")
	record_payment(till, "SMK0000450", total, now_datetime(), "C2B", customer_name="SMOKE ONE")
	check("duplicate notification stored once", frappe.db.count("Mpesa Till Payment", {"name": code1}) == 1)
	code2 = record_payment(till, "SMK0000200", 200, now_datetime(), "C2B", customer_name="SMOKE TWO")

	expect_error(
		"M-Pesa sale without a receipt is blocked",
		lambda: _sale([("MINCE", 0.75)], [("M-Pesa", total)]).submit(),
		"Pick the M-Pesa payment",
	)
	expect_error(
		"wrong amount is blocked",
		lambda: _sale([("MINCE", 0.75)], [("M-Pesa", total)], code2).submit(),
		"selected receipts total",
	)
	expect_error(
		"unknown receipt code is blocked",
		lambda: _sale([("MINCE", 0.75)], [("M-Pesa", total)], "NOPE00000X"),
		"has not been received",
	)

	sale = _sale([("MINCE", 0.75)], [("M-Pesa", total)], code1)
	sale.submit()
	check(f"VAT-inclusive total is {total:g}", abs(flt(sale.grand_total) - total) < 0.01, sale.grand_total)
	check(f"VAT inside the price is {vat:g}", abs(flt(sale.total_taxes_and_charges) - vat) < 0.02,
		  sale.total_taxes_and_charges)
	check(
		"receipt marked as used by the sale",
		frappe.db.get_value("Mpesa Till Payment", code1, "against_invoice") == sale.name,
	)
	expect_error(
		"same receipt cannot be used twice",
		lambda: _sale([("MINCE", 0.75)], [("M-Pesa", total)], code1),
		"already used",
	)

	split = _sale([("MINCE", 0.75)], [("M-Pesa", 200), ("Cash", cash)], code2)
	split.submit()
	check("split M-Pesa + cash sale", split.docstatus == 1)

	print("Returns and refunds")
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	ret = make_sales_return(sale.name)
	for p in ret.payments:
		p.amount = -total if p.mode_of_payment == "M-Pesa" else 0
	ret.insert(ignore_permissions=True)
	ret.submit()
	refund = frappe.db.get_value(
		"Mpesa Refund", {"return_invoice": ret.name}, ["status", "amount", "original_receipts"], as_dict=True
	)
	check(
		"M-Pesa return creates a pending refund",
		refund and refund.status == "Pending" and abs(flt(refund.amount) - total) < 0.01 and refund.original_receipts == code1,
		refund,
	)

	print("Reconciliation report")
	from supermarket_ke.supermarket_ke.report.mpesa_till_reconciliation.mpesa_till_reconciliation import execute

	_, rows, _, _, summary = execute(
		{"mpesa_till": demo.TILL, "from_datetime": str(add_to_date(now_datetime(), hours=-1)),
		 "to_datetime": str(add_to_date(now_datetime(), hours=1))}
	)
	s = {x["label"]: x["value"] for x in summary}
	check("report lists the smoke payments", {code1, code2} <= {r.trans_id for r in rows})
	check("received = used + unused + ignored",
		  abs(s["Received on till"] - s["Used on sales"] - s["Not yet used"]
			  - sum(flt(r.amount) for r in rows if r.status == "Ignored")) < 0.01, s)

	print("Receipt print format")
	pf = frappe.get_doc("Print Format", "Supermarket Receipt")
	html = frappe.render_template(pf.html, {"doc": frappe.get_doc("Sales Invoice", split.name), "_": frappe._})
	for text in ("KRA PIN", "0.75 Kg", code2, "VAT 16%", "TAX INVOICE"):
		check(f"receipt shows {text!r}", text in html)

	print("Callback security")
	allowed = "196.201.212.0/24\n196.201.213.0/24\n196.201.214.0/24"
	check("Safaricom range accepted", ip_allowed("196.201.214.200", allowed))
	check("other IP rejected", not ip_allowed("41.80.1.1", allowed))


def run():
	RESULTS.clear()
	frappe.set_user("Administrator")
	if not frappe.db.exists("POS Profile", demo.PROFILE):
		raise SystemExit("Run supermarket_ke.demo.setup first")
	print("Supermarket KE smoke test")
	try:
		_steps()
	finally:
		frappe.db.rollback()  # leave no test data behind
		frappe.clear_messages()
	print(f"\nSMOKE TEST PASSED: {len(RESULTS)} checks")
	return json.dumps({"passed": len(RESULTS)})
