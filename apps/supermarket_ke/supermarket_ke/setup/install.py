import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "scale_plu",
			"label": "Scale PLU",
			"fieldtype": "Data",
			"insert_after": "stock_uom",
			"search_index": 1,
			"in_standard_filter": 1,
			"description": "PLU / item number programmed on the weighing scale (leading zeros optional)",
		}
	],
	"POS Profile": [
		{
			"fieldname": "mpesa_till",
			"label": "M-Pesa Till",
			"fieldtype": "Link",
			"options": "Mpesa Till",
			"insert_after": "company",
		}
	],
	("Sales Invoice", "POS Invoice"): [
		{
			"fieldname": "mpesa_receipts",
			"label": "M-Pesa Receipts",
			"fieldtype": "Small Text",
			"insert_after": "payments",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": "M-Pesa receipt numbers that paid this sale",
		}
	],
	# POSNext sends the receipt codes on the M-Pesa payment row
	"Sales Invoice Payment": [
		{
			"fieldname": "mpesa_receipts",
			"label": "M-Pesa Receipts",
			"fieldtype": "Small Text",
			"insert_after": "amount",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
		}
	],
}

DEFAULT_RULES = [
	{
		"prefix": "21", "value_type": "Weight", "total_length": 13, "plu_start": 3, "plu_length": 5,
		"value_start": 8, "value_length": 5, "decimals": 3,
		"description": "Weight label: 21 PPPPP WWWWW C (grams)",
	},
	{
		"prefix": "22", "value_type": "Price", "total_length": 13, "plu_start": 3, "plu_length": 5,
		"value_start": 8, "value_length": 5, "decimals": 0,
		"description": "Price label: 22 PPPPP KKKKK C (whole shillings)",
	},
]


def after_install():
	after_migrate()


def after_migrate():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	_default_scale_rules()
	_weighable_kg()


def _default_scale_rules():
	settings = frappe.get_single("Supermarket POS Settings")
	if settings.scale_rules:
		return
	for rule in DEFAULT_RULES:
		settings.append("scale_rules", dict(rule, enabled=1))
	settings.flags.ignore_permissions = True
	settings.save()


def _weighable_kg():
	if frappe.db.exists("UOM", "Kg"):
		frappe.db.set_value("UOM", "Kg", "must_be_whole_number", 0)
	else:
		frappe.get_doc({"doctype": "UOM", "uom_name": "Kg", "must_be_whole_number": 0}).insert(ignore_permissions=True)
