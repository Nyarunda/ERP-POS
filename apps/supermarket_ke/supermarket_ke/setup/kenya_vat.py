"""One-off setup of Kenyan VAT for a company.

	bench --site yoursite execute supermarket_ke.setup.kenya_vat.setup --kwargs "{'company': 'My Supermarket Ltd'}"

Creates (if missing):
  * Account   "VAT Output 16%" (Tax) under Duties and Taxes
  * Item Tax Templates: Kenya VAT 16%, Kenya VAT Zero Rated, Kenya VAT Exempt
  * Sales Taxes and Charges Template "Kenya VAT 16% Inclusive" (prices on the shelf include VAT), set as default
"""

import frappe
from frappe import _

ITEM_TAX_TEMPLATES = [("Kenya VAT 16%", 16), ("Kenya VAT Zero Rated", 0), ("Kenya VAT Exempt", 0)]
SALES_TEMPLATE = "Kenya VAT 16% Inclusive"


def _vat_account(company, abbr):
	existing = frappe.db.get_value("Account", {"company": company, "account_name": "VAT Output 16%"}, "name")
	if existing:
		return existing
	parent = frappe.db.get_value("Account", {"company": company, "account_name": "Duties and Taxes", "is_group": 1}, "name")
	if not parent:
		parent = frappe.db.get_value(
			"Account", {"company": company, "root_type": "Liability", "is_group": 1, "account_type": "Tax"}, "name"
		) or frappe.db.get_value("Account", {"company": company, "account_name": "Current Liabilities", "is_group": 1}, "name")
	if not parent:
		frappe.throw(_("Could not find a Duties and Taxes group account for {0}").format(company))
	acc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": "VAT Output 16%",
			"parent_account": parent,
			"company": company,
			"account_type": "Tax",
			"tax_rate": 16,
		}
	).insert(ignore_permissions=True)
	return acc.name


def setup(company, make_default=True):
	if not frappe.db.exists("Company", company):
		frappe.throw(_("Company {0} not found").format(company))
	abbr = frappe.db.get_value("Company", company, "abbr")
	account = _vat_account(company, abbr)

	created = {"account": account, "item_tax_templates": [], "sales_template": None}
	for title, rate in ITEM_TAX_TEMPLATES:
		name = frappe.db.get_value("Item Tax Template", {"title": title, "company": company}, "name")
		if not name:
			name = (
				frappe.get_doc(
					{
						"doctype": "Item Tax Template",
						"title": title,
						"company": company,
						"taxes": [{"tax_type": account, "tax_rate": rate}],
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		created["item_tax_templates"].append(name)

	name = frappe.db.get_value("Sales Taxes and Charges Template", {"title": SALES_TEMPLATE, "company": company}, "name")
	if not name:
		name = (
			frappe.get_doc(
				{
					"doctype": "Sales Taxes and Charges Template",
					"title": SALES_TEMPLATE,
					"company": company,
					"is_default": 1 if make_default else 0,
					"taxes": [
						{
							"charge_type": "On Net Total",
							"account_head": account,
							"description": "VAT 16%",
							"rate": 16,
							"included_in_print_rate": 1,
						}
					],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	created["sales_template"] = name
	frappe.db.commit()
	print(created)
	return created
