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
	_cashier_can_select_accounts()
	from supermarket_ke.setup.branding import ensure_branding_signature

	ensure_branding_signature()


def _cashier_can_select_accounts():
	"""POSNext cashiers cannot complete a sale on ERPNext v15.12x without this.

	ERPNext's get_party_account() checks "select" permission on the customer's
	receivable account and ignores POSNext's ignore_account_permission flag. "Select"
	lets the role pick an account in a link field; it does not let them open or
	read the chart of accounts. add_permission() copies the standard rules first,
	so other roles keep their access."""
	role = "POSNext Cashier"
	if not frappe.db.exists("Role", role):
		return
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Custom DocPerm", {"parent": "Account", "role": role, "permlevel": 0}):
		add_permission("Account", role, 0)
		# add_permission grants read by default; cashiers only need select
		update_permission_property("Account", role, 0, "read", 0)
	update_permission_property("Account", role, 0, "select", 1)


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
