"""Demo data for trying the app on a fresh site (Docker or bench).

	bench --site <site> execute supermarket_ke.demo.setup
	bench --site <site> execute supermarket_ke.demo.pay --kwargs "{'amount': 450, 'name': 'WANJIKU'}"

setup() is safe to run more than once. pay() creates a fake till payment and only works
when the demo till is in Sandbox mode. Never use it on a live till.
"""

import random
import string

import frappe
from frappe.utils import now_datetime

COMPANY = "Duka Supermarket Ltd"
ABBR = "DS"
TILL = "Demo Till"
PROFILE = "Till 1"


def _first(doctype, filters):
	return frappe.db.get_value(doctype, filters, "name")


def _company():
	if frappe.db.exists("Company", COMPANY):
		return
	if not frappe.db.get_single_value("System Settings", "setup_complete"):
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		year = now_datetime().year
		setup_complete(
			{
				"language": "English",
				"country": "Kenya",
				"timezone": "Africa/Nairobi",
				"currency": "KES",
				"full_name": "Admin",
				"email": "admin@example.com",
				"password": "admin",
				"company_name": COMPANY,
				"company_abbr": ABBR,
				"chart_of_accounts": "Standard",
				"fy_start_date": f"{year}-01-01",
				"fy_end_date": f"{year}-12-31",
				"setup_demo": 0,
			}
		)
	else:
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": COMPANY,
				"abbr": ABBR,
				"default_currency": "KES",
				"country": "Kenya",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	frappe.db.set_value("Company", COMPANY, "tax_id", "P051234567X")


def _item(code, name, uom, rate, template, plu=None, barcode=None):
	if frappe.db.exists("Item", code):
		return
	doc = {
		"doctype": "Item",
		"item_code": code,
		"item_name": name,
		"item_group": _first("Item Group", {"is_group": 0}) or "All Item Groups",
		"stock_uom": uom,
		"is_stock_item": 0,
		"taxes": [{"item_tax_template": f"{template} - {ABBR}"}],
	}
	if plu:
		doc["scale_plu"] = plu
	if barcode:
		doc["barcodes"] = [{"barcode": barcode}]
	frappe.get_doc(doc).insert(ignore_permissions=True)
	frappe.get_doc(
		{"doctype": "Item Price", "item_code": code, "price_list": "Standard Selling", "price_list_rate": rate}
	).insert(ignore_permissions=True)


def _mode_of_payment(name, account_type):
	acc = _first("Account", {"company": COMPANY, "account_type": account_type, "is_group": 0})
	if not acc and account_type == "Bank":
		parent = _first("Account", {"company": COMPANY, "account_name": "Bank Accounts", "is_group": 1})
		acc = (
			frappe.get_doc(
				{"doctype": "Account", "account_name": "M-Pesa Till", "parent_account": parent,
				 "company": COMPANY, "account_type": "Bank"}
			)
			.insert(ignore_permissions=True)
			.name
		)
	if not frappe.db.exists("Mode of Payment", name):
		frappe.get_doc(
			{"doctype": "Mode of Payment", "mode_of_payment": name, "type": "Phone" if account_type == "Bank" else "Cash",
			 "accounts": [{"company": COMPANY, "default_account": acc}]}
		).insert(ignore_permissions=True)
	else:
		mop = frappe.get_doc("Mode of Payment", name)
		if not any(a.company == COMPANY for a in mop.accounts):
			mop.append("accounts", {"company": COMPANY, "default_account": acc})
			mop.save(ignore_permissions=True)


def setup():
	frappe.set_user("Administrator")
	_company()

	from supermarket_ke.setup.kenya_vat import setup as vat_setup

	vat_setup(COMPANY)

	_item("TOMATO", "Tomatoes (loose)", "Kg", 120, "Kenya VAT Exempt", plu="123")
	_item("MINCE", "Beef mince", "Kg", 600, "Kenya VAT 16%", plu="45")
	_item("SODA", "Soda 500ml", "Nos", 60, "Kenya VAT 16%", barcode="6001234500017")

	_mode_of_payment("Cash", "Cash")
	_mode_of_payment("M-Pesa", "Bank")

	if not frappe.db.exists("Mpesa Till", TILL):
		frappe.get_doc(
			{"doctype": "Mpesa Till", "till_name": TILL, "environment": "Sandbox",
			 "transaction_type": "CustomerBuyGoodsOnline", "business_shortcode": "174379",
			 "till_number": "174379", "mode_of_payment": "M-Pesa"}
		).insert(ignore_permissions=True)

	customer = _first("Customer", {"customer_name": "Walk-In Customer"})
	if not customer:
		customer = (
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": "Walk-In Customer",
				 "customer_group": _first("Customer Group", {"is_group": 0}),
				 "territory": _first("Territory", {"is_group": 0})}
			)
			.insert(ignore_permissions=True)
			.name
		)

	if not frappe.db.exists("POS Profile", PROFILE):
		frappe.get_doc(
			{
				"doctype": "POS Profile",
				"__newname": PROFILE,
				"company": COMPANY,
				"warehouse": frappe.db.exists("Warehouse", f"Stores - {ABBR}")
				or _first("Warehouse", {"company": COMPANY, "is_group": 0, "warehouse_type": ["!=", "Transit"]}),
				"selling_price_list": "Standard Selling",
				"currency": "KES",
				"customer": customer,
				"write_off_account": frappe.db.get_value("Company", COMPANY, "write_off_account")
				or _first("Account", {"company": COMPANY, "account_name": "Write Off"}),
				"write_off_cost_center": frappe.db.get_value("Company", COMPANY, "cost_center"),
				"taxes_and_charges": f"Kenya VAT 16% Inclusive - {ABBR}",
				"mpesa_till": TILL,
				"print_format": "Supermarket Receipt",
				"update_stock": 1,
				"payments": [{"mode_of_payment": "Cash", "default": 1}, {"mode_of_payment": "M-Pesa"}],
				"applicable_for_users": [{"user": "Administrator", "default": 1}],
			}
		).insert(ignore_permissions=True)

	# POSNext's own per-profile settings: shelf prices include VAT
	if frappe.db.exists("DocType", "POS Settings") and frappe.get_meta("POS Settings").has_field("pos_profile"):
		name = frappe.db.get_value("POS Settings", {"pos_profile": PROFILE}, "name")
		ps = frappe.get_doc("POS Settings", name) if name else frappe.new_doc("POS Settings")
		ps.pos_profile = PROFILE
		ps.enabled = 1
		ps.tax_inclusive = 1
		ps.save(ignore_permissions=True)

	_cashier()
	_stock_items()
	frappe.db.commit()
	print(f"Demo ready: company {COMPANY}, POS Profile '{PROFILE}', till '{TILL}' (Sandbox).")
	print(f"Cashier login: {CASHIER_EMAIL} (password in supermarket_ke/demo.py; demo only).")
	print("Scale labels to try: 2100123007356 (0.735 kg tomatoes), 2200045004508 (KES 450 of mince).")


# Stock items for "Stock at the till": code, name, uom, price, VAT template, opening qty, reorder level, scale PLU
STOCK_ITEMS = [
	("SOAP", "Bar Soap 800g", "Nos", 180, "Kenya VAT 16%", 24, None, None),
	("TISSUE", "Toilet Tissue 10-pack", "Nos", 450, "Kenya VAT 16%", 4, 6, None),
	("BEEF", "Beef Steak (loose)", "Kg", 750, "Kenya VAT Exempt", 0.735, 0.5, "46"),
	("CANDLES", "Candles 6-pack", "Nos", 120, "Kenya VAT 16%", 0, None, None),
]


def _stock_items():
	"""Stock items with opening stock in the till's warehouse (posted once)."""
	warehouse = frappe.db.get_value("POS Profile", PROFILE, "warehouse")
	if not warehouse:
		return
	opening = []
	for code, name, uom, rate, template, qty, reorder, plu in STOCK_ITEMS:
		if not frappe.db.exists("Item", code):
			doc = {
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": _first("Item Group", {"is_group": 0}) or "All Item Groups",
				"stock_uom": uom,
				"is_stock_item": 1,
				"valuation_rate": round(rate * 0.7, 2),
				"taxes": [{"item_tax_template": f"{template} - {ABBR}"}],
			}
			if plu:
				doc["scale_plu"] = plu
			if reorder is not None:
				doc["reorder_levels"] = [
					{"warehouse": warehouse, "warehouse_reorder_level": reorder,
					 "warehouse_reorder_qty": max(reorder * 2, 1), "material_request_type": "Purchase"}
				]
			frappe.get_doc(doc).insert(ignore_permissions=True)
			frappe.get_doc(
				{"doctype": "Item Price", "item_code": code, "price_list": "Standard Selling", "price_list_rate": rate}
			).insert(ignore_permissions=True)
		has_stock_history = frappe.db.exists("Stock Ledger Entry", {"item_code": code, "is_cancelled": 0})
		if qty and not has_stock_history:
			opening.append({"item_code": code, "warehouse": warehouse, "qty": qty,
							"valuation_rate": round(rate * 0.7, 2)})
	if opening:
		company = frappe.get_cached_doc("Company", COMPANY)
		reco = frappe.get_doc(
			{
				"doctype": "Stock Reconciliation",
				"company": COMPANY,
				"purpose": "Stock Reconciliation",
				# the first stock posted for a company is an opening entry, which ERPNext books against
				# Temporary Opening (an asset/liability account), not Stock Adjustment
				"expense_account": _first(
					"Account", {"company": COMPANY, "account_type": "Temporary", "is_group": 0}
				)
				or company.stock_adjustment_account,
				"cost_center": company.cost_center,
				"items": opening,
			}
		)
		reco.insert(ignore_permissions=True)
		reco.submit()


CASHIER_EMAIL = "cashier@duka.test"
CASHIER_PASSWORD = "Cashier@2026"  # demo/test only; real cashiers set their own


def _cashier():
	"""A till login with POSNext's cashier role only (no desk admin rights)."""
	role = "POSNext Cashier" if frappe.db.exists("Role", "POSNext Cashier") else "Sales User"
	if not frappe.db.exists("User", CASHIER_EMAIL):
		user = frappe.get_doc(
			{"doctype": "User", "email": CASHIER_EMAIL, "first_name": "Jane", "last_name": "Cashier",
			 "send_welcome_email": 0, "roles": [{"role": role}]}
		)
		user.insert(ignore_permissions=True)
		from frappe.utils.password import update_password

		update_password(CASHIER_EMAIL, CASHIER_PASSWORD)
	profile = frappe.get_doc("POS Profile", PROFILE)
	if not any(u.user == CASHIER_EMAIL for u in profile.applicable_for_users):
		profile.append("applicable_for_users", {"user": CASHIER_EMAIL})
		profile.save(ignore_permissions=True)


def pay(amount, name="TEST CUSTOMER"):
	"""Pretend a customer paid the demo till (Sandbox only)."""
	till = frappe.get_doc("Mpesa Till", TILL)
	if till.environment != "Sandbox":
		frappe.throw("pay() only works on a Sandbox till")
	from supermarket_ke.till.callbacks import record_payment

	code = "TST" + "".join(random.choices(string.ascii_uppercase + string.digits, k=7))
	record_payment(till, code, float(amount), now_datetime(), "C2B", msisdn="2547 ***** 000", customer_name=name)
	frappe.db.commit()
	print(f"Till payment {code} for KES {amount} from {name} recorded.")
	return code
