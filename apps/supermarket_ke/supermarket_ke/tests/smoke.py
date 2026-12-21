"""End-to-end smoke test on a site that has the demo data (supermarket_ke.demo.setup).

	bench --site <site> execute supermarket_ke.tests.smoke.run

Every section runs even if an earlier one fails; the run ends with a short summary.
Each run is also saved as a printable HTML report in the site's private files
(Desk > File, "smoke-test-...html"). Everything the test creates in the database
is rolled back. Exits non-zero when any check fails (for CI).
"""

import html as html_lib
import json
import sys
import traceback

import frappe
from frappe.utils import add_to_date, flt, now_datetime

from supermarket_ke import demo

RESULTS = []  # (section, name, passed, detail)
NOTES = []
_section = {"name": ""}


def section(name):
	_section["name"] = name
	print(name)


def note(text):
	NOTES.append(text)
	print(f"  note: {text}")


def check(name, condition, detail=""):
	passed = bool(condition)
	detail = "" if passed else str(detail)[:400]
	RESULTS.append((_section["name"], name, passed, detail))
	print(f"  {'PASS' if passed else 'FAIL'}  {name}" + (f"  ({detail[:160]})" if detail else ""))
	return passed


def expect_error(name, fn, text):
	try:
		fn()
	except frappe.ValidationError as e:
		return check(name, text in str(e), str(e)[:200])
	finally:
		frappe.clear_messages()
	return check(name, False, "no error was raised")


def with_check_digit(code12):
	total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(code12))
	return code12 + str((10 - total % 10) % 10)


def _sale(items, payments, mpesa_codes=None, update_stock=0):
	"""A POS Sales Invoice built the way POSNext sends it (codes on the M-Pesa payment row)."""
	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": demo.COMPANY,
			"customer": "Walk-In Customer",
			"is_pos": 1,
			"pos_profile": demo.PROFILE,
			"update_stock": update_stock,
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


def _prices(ctx):
	from supermarket_ke.scale import _price_list_rate

	price_list = frappe.db.get_value("POS Profile", demo.PROFILE, "selling_price_list")
	rate = _price_list_rate("MINCE", price_list, "Kg")
	ctx.update(rate=rate, label_qty=flt(450 / rate, 3) if rate else 0, total=flt(0.75 * rate, 2))
	ctx.update(vat=flt(ctx["total"] * 16 / 116, 2), cash=flt(ctx["total"] - 200, 2))
	check("mince has a price", rate > 0, f"no price for MINCE in {price_list}")
	rules = frappe.get_all("Pricing Rule", filters={"disable": 0, "selling": 1}, fields=["name", "title"])
	if rules or rate != 600:
		note(f"mince is KES {rate:g}/kg on this site; active pricing rules ignored by this test: "
			 + (", ".join(r.title or r.name for r in rules) or "none"))


def _scale(ctx):
	from supermarket_ke.scale import resolve_scale_barcode

	label_qty = ctx["label_qty"]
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
		# the till skips stock checks only when it knows the item is not a stock item (20 Dec end-to-end test)
		r = search_by_barcode(with_check_digit("210012301250"), demo.PROFILE)
		check("a non-stock weighed item scanned by label says it is not a stock item",
			  r.get("item_code") == "TOMATO" and r.get("is_stock_item") == 0 and abs(flt(r.get("resolved_qty")) - 1.25) < 0.0005,
			  {k: r.get(k) for k in ("item_code", "is_stock_item", "resolved_qty")})
		r = search_by_barcode("6001234500017", demo.PROFILE)
		check("a non-stock item scanned by barcode says it is not a stock item",
			  r.get("item_code") == "SODA" and r.get("is_stock_item") == 0, {k: r.get(k) for k in ("item_code", "is_stock_item")})
		# the till shows VAT per line from Item Tax Templates (21 Dec: exempt beef showed 16% on screen)
		from supermarket_ke.till.pos import item_tax_rates

		rates = item_tax_rates(demo.PROFILE)["items"]
		beef_vat, soap_vat = list((rates.get("BEEF") or {}).values()), list((rates.get("SOAP") or {}).values())
		check("the till gets 0% VAT for exempt beef and 16% for soap", beef_vat == [0] and soap_vat == [16],
			  {"BEEF": rates.get("BEEF"), "SOAP": rates.get("SOAP")})
	if frappe.db.exists("DocType", "BrainWise Branding"):
		from supermarket_ke.setup.branding import ensure_branding_signature

		ensure_branding_signature()
		check("POSNext branding has its signature (no hourly Error Log entry)",
			  bool(frappe.db.get_single_value("BrainWise Branding", "encrypted_signature"))
			  or not frappe.db.get_single_value("BrainWise Branding", "enabled"))



def _mpesa(ctx):
	from supermarket_ke.till.callbacks import record_payment

	total, vat, cash = ctx["total"], ctx["vat"], ctx["cash"]
	till = frappe.get_doc("Mpesa Till", demo.TILL)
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
	ctx.update(sale=sale, split=split, code1=code1, code2=code2)


def _returns(ctx):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	total, code1 = ctx["total"], ctx["code1"]
	ret = make_sales_return(ctx["sale"].name)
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



def _report(ctx):
	from supermarket_ke.supermarket_ke.report.mpesa_till_reconciliation.mpesa_till_reconciliation import execute

	_, rows, _, _, summary = execute(
		{"mpesa_till": demo.TILL, "from_datetime": str(add_to_date(now_datetime(), hours=-1)),
		 "to_datetime": str(add_to_date(now_datetime(), hours=1))}
	)
	s = {x["label"]: x["value"] for x in summary}
	check("report lists the smoke payments", {ctx["code1"], ctx["code2"]} <= {r.trans_id for r in rows})
	check("received = used + unused + ignored",
		  abs(s["Received on till"] - s["Used on sales"] - s["Not yet used"]
			  - sum(flt(r.amount) for r in rows if r.status == "Ignored")) < 0.01, s)



def _receipt(ctx):
	pf = frappe.get_doc("Print Format", "Supermarket Receipt")
	html = frappe.render_template(pf.html, {"doc": frappe.get_doc("Sales Invoice", ctx["split"].name), "_": frappe._})
	for text in ("KRA PIN", "0.75 Kg", ctx["code2"], "VAT 16%", "TAX INVOICE"):
		check(f"receipt shows {text!r}", text in html)



def _security(ctx):
	from supermarket_ke.till.callbacks import ip_allowed

	allowed = "196.201.212.0/24\n196.201.213.0/24\n196.201.214.0/24"
	check("Safaricom range accepted", ip_allowed("196.201.214.200", allowed))
	check("other IP rejected", not ip_allowed("41.80.1.1", allowed))


def _callbacks(ctx):
	"""No M-Pesa callback is lost: stored first, processed after, retried when processing fails."""
	from unittest.mock import patch

	from supermarket_ke.till import callbacks

	till = frappe.get_doc("Mpesa Till", demo.TILL)
	c2b = {"TransID": "SMKCB00001", "TransAmount": "150.00", "TransTime": "20261217101500", "MSISDN": "254700000001",
		   "FirstName": "SMOKE", "BillRefNumber": "x"}
	log = callbacks.receive(till, "C2B", c2b, c2b["TransID"])
	check("a C2B callback is processed", callbacks.handle(log, commit=False) == "Processed"
		  and frappe.db.exists("Mpesa Till Payment", "SMKCB00001"))

	c2b2 = dict(c2b, TransID="SMKCB00002")
	log2 = callbacks.receive(till, "C2B", c2b2, c2b2["TransID"])
	with patch.object(callbacks, "record_payment", side_effect=RuntimeError("database hiccup")):
		status = callbacks.handle(log2, commit=False)
	kept = frappe.db.get_value("Mpesa Callback Log", log2, ["status", "error", "payload"], as_dict=True)
	check("a failed callback is kept, marked Failed with the error", status == "Failed" and "database hiccup" in (kept.error or "")
		  and "SMKCB00002" in kept.payload and not frappe.db.exists("Mpesa Till Payment", "SMKCB00002"), kept)
	check("the retry records the payment", callbacks.handle(log2, commit=False) == "Processed"
		  and frappe.db.exists("Mpesa Till Payment", "SMKCB00002")
		  and frappe.db.get_value("Mpesa Callback Log", log2, "attempts") == 2)

	bad = dict(c2b, TransID="SMKCB00004", TransAmount="abc")
	check("a callback with an unreadable amount is kept as Failed, never saved as KES 0",
		  callbacks.handle(callbacks.receive(till, "C2B", bad, bad["TransID"]), commit=False) == "Failed"
		  and not frappe.db.exists("Mpesa Till Payment", "SMKCB00004"))

	def stk(checkout, code, receipt=None):
		body = {"stkCallback": {"CheckoutRequestID": checkout, "ResultCode": code, "ResultDesc": "x"}}
		if receipt:
			body["stkCallback"]["CallbackMetadata"] = {"Item": [
				{"Name": "Amount", "Value": 75}, {"Name": "MpesaReceiptNumber", "Value": receipt},
				{"Name": "TransactionDate", "Value": 20261217101600}, {"Name": "PhoneNumber", "Value": 254700000002}]}
		return callbacks.handle(callbacks.receive(till, "STK", {"Body": body}, checkout), commit=False)

	check("an STK payment whose request is not saved yet is still recorded",
		  stk("ws_CO_SMOKE_RACE", 0, "SMKCB00003") == "Processed" and frappe.db.exists("Mpesa Till Payment", "SMKCB00003"))
	check("an unknown STK callback without payment is kept as Ignored", stk("ws_CO_SMOKE_NONE", 1032) == "Ignored")

	from supermarket_ke.till.pos import expire_stale_stk_requests

	req = frappe.get_doc({"doctype": "Mpesa STK Request", "checkout_request_id": "ws_CO_SMOKE_OLD", "mpesa_till": till.name,
						  "pos_profile": demo.PROFILE, "phone": "254700000003", "amount": 10, "status": "Pending",
						  "requested_by": "Administrator"}).insert(ignore_permissions=True)
	frappe.db.set_value("Mpesa STK Request", req.name, "creation", add_to_date(now_datetime(), minutes=-30), update_modified=False)
	expire_stale_stk_requests()
	check("an STK request with no answer becomes No Callback, not Failed",
		  frappe.db.get_value("Mpesa STK Request", req.name, "status") == "No Callback")


def _till_access(ctx):
	"""A cashier sees and uses only the tills (POS Profiles) assigned to them."""
	from supermarket_ke.till import pos

	other = frappe.get_doc({"doctype": "User", "email": "smoke-other-cashier@duka.test", "first_name": "Smoke",
							"send_welcome_email": 0, "roles": [{"role": "POSNext Cashier"}]}).insert(ignore_permissions=True)
	profile = frappe.get_doc("POS Profile", demo.PROFILE)
	profile.set("applicable_for_users", [{"user": demo.CASHIER_EMAIL, "default": 1}])
	profile.flags.ignore_validate = True
	profile.save(ignore_permissions=True)
	try:
		frappe.set_user(other.name)
		try:
			pos.get_unclaimed_payments(demo.PROFILE)
			check("a cashier not on this till cannot read its M-Pesa payments", False, "no error was raised")
		except frappe.PermissionError:
			check("a cashier not on this till cannot read its M-Pesa payments", True)
		try:
			pos.send_stk_push(demo.PROFILE, "0700000004", 10)
			check("a cashier not on this till cannot send prompts from it", False, "no error was raised")
		except frappe.PermissionError:
			check("a cashier not on this till cannot send prompts from it", True)
		frappe.set_user(demo.CASHIER_EMAIL)
		check("the assigned cashier can", isinstance(pos.get_unclaimed_payments(demo.PROFILE), list))
	finally:
		frappe.set_user("Administrator")
		frappe.clear_messages()

	cache, phone = frappe.cache(), "254700000005"
	keys = [f"{frappe.local.site}:ske_stk:phone:{phone}", f"{frappe.local.site}:ske_stk:user:Administrator"]
	for k in keys:
		cache.delete(k)
	try:
		for _ in range(3):
			pos._stk_rate_limit(phone)
		pos._stk_rate_limit(phone)
		check("a 4th prompt to one number within 2 minutes is refused", False, "no error was raised")
	except frappe.ValidationError as e:
		check("a 4th prompt to one number within 2 minutes is refused", "Too many" in str(e), e)
	finally:
		for k in keys:
			cache.delete(k)
		frappe.clear_messages()


def _stock(ctx):
	from supermarket_ke.scale import _price_list_rate
	from supermarket_ke.stock import get_low_stock_levels

	codes = [row[0] for row in demo.STOCK_ITEMS]
	stock_items = frappe.get_all("Item", filters={"name": ["in", codes], "is_stock_item": 1}, pluck="name")
	if not check("demo stock items present", len(stock_items) == len(codes),
				 "run supermarket_ke.demo.setup again to add the stock items"):
		return

	res = get_low_stock_levels(demo.PROFILE)
	check("reorder level used as the low level", res["levels"].get("TISSUE") == 6, res["levels"])
	check("items without a reorder level use the default", "SOAP" not in res["levels"], res["levels"])
	if res["default"] != 10:
		note(f"Low Stock Level in Supermarket POS Settings is {res['default']:g}")

	frappe.db.set_single_value("Supermarket POS Settings", "low_stock_level", 4)
	frappe.clear_document_cache("Supermarket POS Settings", "Supermarket POS Settings")
	check("default comes from Supermarket POS Settings", get_low_stock_levels(demo.PROFILE)["default"] == 4)

	frappe.set_user("Guest")
	try:
		get_low_stock_levels(demo.PROFILE)
		check("someone who may not sell is refused", False, "no error was raised")
	except frappe.PermissionError:
		check("someone who may not sell is refused", True)
	finally:
		frappe.set_user("Administrator")
		frappe.clear_messages()

	warehouse = res["warehouse"]
	before = flt(frappe.db.get_value("Bin", {"item_code": "SOAP", "warehouse": warehouse}, "actual_qty"))
	if before < 3:
		note(f"bar soap has only {before:g} in {warehouse}; stock-movement check skipped")
		return
	price = _price_list_rate("SOAP", frappe.db.get_value("POS Profile", demo.PROFILE, "selling_price_list"), "Nos")
	sale = _sale([("SOAP", 3)], [("Cash", flt(3 * price, 2))], update_stock=1)
	sale.submit()
	after = flt(frappe.db.get_value("Bin", {"item_code": "SOAP", "warehouse": warehouse}, "actual_qty"))
	check(f"selling 3 bar soap takes stock from {before:g} to {before - 3:g}", abs(after - (before - 3)) < 0.001, after)


def _plan_limits(ctx):
	"""A shop on the ERP-POS SaaS cannot have more tills than its plan (ske_max_tills in site_config)."""
	from unittest.mock import patch

	enabled = frappe.db.count("POS Profile", {"disabled": 0})

	def extra_till():
		till = frappe.copy_doc(frappe.get_doc("POS Profile", demo.PROFILE))
		till.name = till.__newname = f"Smoke Till {frappe.generate_hash(length=5)}"
		till.disabled = 0
		till.applicable_for_users = []  # a user can have only one default till
		till.insert(ignore_permissions=True)
		return till

	with patch.dict(frappe.local.conf, {"ske_max_tills": enabled, "ske_plan": "Smoke Plan", "ske_brand": "ERP-POS"}):
		try:
			extra_till()
			check(f"a till beyond the plan's {enabled} is refused", False, "it was saved")
		except frappe.ValidationError as e:
			check(f"a till beyond the plan's {enabled} is refused", "Smoke Plan" in str(e), str(e))
		finally:
			frappe.clear_messages()
	with patch.dict(frappe.local.conf, {"ske_max_tills": enabled + 1}):
		check("a bigger plan allows it", bool(extra_till().name))
	with patch.dict(frappe.local.conf, {"ske_max_tills": 0}):
		check("no plan limit (own server) allows any number", bool(extra_till().name))


SECTIONS = [
	("Prices on this site", _prices, []),
	("Scale labels", _scale, ["label_qty"]),
	("M-Pesa till", _mpesa, ["total"]),
	("Returns and refunds", _returns, ["sale"]),
	("Reconciliation report", _report, ["code1"]),
	("Receipt print format", _receipt, ["split"]),
	("Callback security", _security, []),
	("M-Pesa callbacks are never lost", _callbacks, []),
	("Till access", _till_access, []),
	("Stock at the till", _stock, []),
	("Plan limits (SaaS)", _plan_limits, []),
]


def _versions():
	out = {}
	for app in ("frappe", "erpnext", "pos_next", "supermarket_ke", "barcode_resolver"):
		try:
			out[app] = frappe.get_attr(f"{app}.__version__")
		except Exception:
			pass
	return out


def _save_report(started, finished):
	"""Write a printable HTML report into the site's private files; returns the File doc."""
	passed = sum(1 for r in RESULTS if r[2])
	failed = [r for r in RESULTS if not r[2]]
	esc = html_lib.escape
	rows, current = [], None
	for sec, name, ok, detail in RESULTS:
		if sec != current:
			rows.append(f'<tr class="sec"><td colspan="3">{esc(sec)}</td></tr>')
			current = sec
		rows.append(
			f'<tr class="{"ok" if ok else "bad"}"><td>{"PASS" if ok else "FAIL"}</td>'
			f"<td>{esc(name)}</td><td>{esc(detail)}</td></tr>"
		)
	versions = ", ".join(f"{k} {v}" for k, v in _versions().items())
	verdict = "PASSED" if not failed else f"FAILED ({len(failed)} of {len(RESULTS)})"
	doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Smoke test {esc(frappe.local.site)}</title>
<style>
body{{font-family:Arial,sans-serif;margin:24px;color:#111}} h1{{font-size:20px;margin:0 0 4px}}
.meta{{color:#555;font-size:12px;margin-bottom:12px}} .verdict{{font-size:18px;font-weight:bold;margin:10px 0;
color:{"#137333" if not failed else "#b3261e"}}} table{{border-collapse:collapse;width:100%;font-size:13px}}
td{{border-bottom:1px solid #ddd;padding:4px 6px;vertical-align:top}} tr.sec td{{background:#f2f2f2;font-weight:bold}}
tr.ok td:first-child{{color:#137333;font-weight:bold}} tr.bad td{{background:#fdecea}} tr.bad td:first-child{{color:#b3261e;font-weight:bold}}
ul{{font-size:13px}} @media print{{body{{margin:10mm}}}}
</style></head><body>
<h1>Supermarket KE smoke test</h1>
<div class="meta">Site: {esc(frappe.local.site)} &middot; Started: {started:%Y-%m-%d %H:%M:%S} &middot;
Finished: {finished:%H:%M:%S}<br>Versions: {esc(versions)}</div>
<div class="verdict">{verdict}: {passed} passed, {len(failed)} failed</div>
{"<h3>Notes</h3><ul>" + "".join(f"<li>{esc(n)}</li>" for n in NOTES) + "</ul>" if NOTES else ""}
<table><tr><th align="left">Result</th><th align="left">Check</th><th align="left">Details</th></tr>{"".join(rows)}</table>
<p class="meta">Test data was rolled back; this report is the only thing kept.</p>
</body></html>"""
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"smoke-test-{started:%Y%m%d-%H%M%S}.html",
			"is_private": 1,
			"content": doc.encode(),
		}
	)
	file.insert(ignore_permissions=True)
	frappe.db.commit()
	return file


def run():
	RESULTS.clear()
	NOTES.clear()
	frappe.set_user("Administrator")
	if not frappe.db.exists("POS Profile", demo.PROFILE):
		print("Demo data not found. Run first: bench --site <site> execute supermarket_ke.demo.setup")
		sys.exit(2)
	started = now_datetime()
	print(f"Supermarket KE smoke test on {frappe.local.site}\n")
	ctx = {}
	try:
		for name, fn, needs in SECTIONS:
			section(name)
			missing = [k for k in needs if k not in ctx]
			if missing:
				check(f"{name} (skipped)", False, "an earlier section failed before it could prepare test data")
				continue
			try:
				fn(ctx)
			except Exception as e:
				frappe.clear_messages()
				frames = traceback.extract_tb(e.__traceback__)
				ours = [f for f in frames if "supermarket_ke" in f.filename or "barcode_resolver" in f.filename]
				where = (ours or frames)[-1]
				check(f"{name} finished", False,
					  f"{type(e).__name__}: {e} (at {where.filename.split('apps/')[-1]}, line {where.lineno})")
	finally:
		frappe.db.rollback()  # leave no test data behind
		frappe.clear_messages()

	failed = [r for r in RESULTS if not r[2]]
	report = None
	try:
		report = _save_report(started, now_datetime())
	except Exception as e:
		print(f"\n(could not save the report: {e})")

	print("\n" + "=" * 60)
	if failed:
		print(f"SMOKE TEST FAILED: {len(failed)} of {len(RESULTS)} checks failed")
		for sec, name, _, detail in failed:
			print(f"  - [{sec}] {name}" + (f"\n      {detail[:300]}" if detail else ""))
	else:
		print(f"SMOKE TEST PASSED: {len(RESULTS)} checks")
	if report:
		print(f"Report saved: {report.file_url}")
		print(f"  open in ERPNext:  /app/file/{report.name}")
		print(f"  copy to your PC:  docker compose -f docker/compose.yaml cp "
			  f"backend:/home/frappe/frappe-bench/sites/{frappe.local.site}/private/files/{report.file_name} .")
	print("=" * 60)
	if failed:
		sys.exit(1)  # non-zero for CI, without a Python traceback
	return json.dumps({"passed": len(RESULTS)})
