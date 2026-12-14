"""Ties POS sales to M-Pesa till receipts so the M-Pesa total on a sale is always backed by real money."""

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

TOLERANCE = 0.01


def parse_codes(value):
	seen = []
	for code in (value or "").replace(",", " ").split():
		code = code.strip().upper()
		if code and code not in seen:
			seen.append(code)
	return seen


def _till_for(doc, allow_return=False):
	if doc.doctype == "Sales Invoice" and (not doc.get("is_pos") or doc.get("is_consolidated")):
		return None
	if (doc.get("is_return") and not allow_return) or not doc.get("pos_profile"):
		return None
	till_name = frappe.db.get_value("POS Profile", doc.pos_profile, "mpesa_till")
	if not till_name:
		return None
	till = frappe.get_cached_doc("Mpesa Till", till_name)
	return till if till.enabled else None


def _mpesa_paid(doc, till):
	return sum(flt(p.amount) for p in doc.get("payments") or [] if p.mode_of_payment == till.mode_of_payment)


def invoice_codes(doc):
	"""Receipt codes from the invoice field (built-in POS) and the payment rows (POSNext)."""
	codes = parse_codes(doc.get("mpesa_receipts"))
	for p in doc.get("payments") or []:
		for code in parse_codes(p.get("mpesa_receipts")):
			if code not in codes:
				codes.append(code)
	return codes


def validate(doc, method=None):
	till = _till_for(doc)
	if not till:
		return
	codes = invoice_codes(doc)
	doc.mpesa_receipts = ", ".join(codes) if codes else None
	paid = _mpesa_paid(doc, till)
	# drafts are saved while the cashier is still taking payment; only enforce on submit
	enforce = till.enforce_receipts and doc.docstatus == 1

	if not codes:
		if enforce and paid > TOLERANCE:
			frappe.throw(
				_("Pick the M-Pesa payment(s) received on till {0} before completing this sale.").format(
					till.till_number or till.business_shortcode
				),
				title=_("M-Pesa payment not confirmed"),
			)
		return

	rows = frappe.get_all(
		"Mpesa Till Payment",
		filters={"name": ["in", codes]},
		fields=["name", "amount", "status", "mpesa_till", "against_doctype", "against_invoice"],
		ignore_permissions=True,
	)
	found = {r.name: r for r in rows}
	for code in codes:
		row = found.get(code)
		if not row:
			frappe.throw(_("M-Pesa receipt {0} has not been received on any till").format(code))
		if row.mpesa_till != till.name:
			frappe.throw(_("M-Pesa receipt {0} was paid to a different till ({1})").format(code, row.mpesa_till))
		if row.status == "Ignored":
			frappe.throw(_("M-Pesa receipt {0} is marked Ignored").format(code))
		if row.status == "Claimed" and not (row.against_doctype == doc.doctype and row.against_invoice == doc.name):
			frappe.throw(_("M-Pesa receipt {0} is already used on {1}").format(code, row.against_invoice))

	received = sum(flt(r.amount) for r in rows)
	if enforce and abs(received - paid) > TOLERANCE:
		frappe.throw(
			_("M-Pesa amount on this sale is {0} but the selected receipts total {1}.").format(
				frappe.format_value(paid, {"fieldtype": "Currency"}),
				frappe.format_value(received, {"fieldtype": "Currency"}),
			),
			title=_("M-Pesa amount mismatch"),
		)


def on_submit(doc, method=None):
	if doc.get("is_return"):
		_create_refund(doc)
		return
	till = _till_for(doc)
	codes = invoice_codes(doc)
	if not till or not codes:
		return
	for code in codes:
		# row lock so two tills cannot claim the same payment at the same moment
		row = frappe.db.sql(
			"""select name, status, against_doctype, against_invoice
			from `tabMpesa Till Payment` where name=%s for update""",
			code,
			as_dict=True,
		)
		if not row:
			frappe.throw(_("M-Pesa receipt {0} not found").format(code))
		row = row[0]
		if row.status == "Claimed" and not (row.against_doctype == doc.doctype and row.against_invoice == doc.name):
			frappe.throw(_("M-Pesa receipt {0} was just used on {1}").format(code, row.against_invoice))
		frappe.db.set_value(
			"Mpesa Till Payment",
			code,
			{
				"status": "Claimed",
				"against_doctype": doc.doctype,
				"against_invoice": doc.name,
				"claimed_by": frappe.session.user,
				"claimed_on": now_datetime(),
			},
		)


def _create_refund(doc):
	"""A return that pays money back on the M-Pesa mode creates a Pending Mpesa Refund."""
	till = _till_for(doc, allow_return=True)
	if not till:
		return
	refund = -sum(flt(p.amount) for p in doc.get("payments") or [] if p.mode_of_payment == till.mode_of_payment)
	if refund <= TOLERANCE:
		return
	codes, customer, msisdn = [], None, None
	if doc.get("return_against") and frappe.db.exists(doc.doctype, doc.return_against):
		codes = invoice_codes(frappe.get_doc(doc.doctype, doc.return_against))
		if codes:
			first = frappe.db.get_value("Mpesa Till Payment", codes[0], ["customer_name", "msisdn"], as_dict=True)
			if first:
				customer, msisdn = first.customer_name, first.msisdn
	frappe.get_doc(
		{
			"doctype": "Mpesa Refund",
			"status": "Pending",
			"amount": refund,
			"mpesa_till": till.name,
			"customer_name": customer or doc.get("customer_name"),
			"msisdn": msisdn,
			"original_receipts": ", ".join(codes),
			"invoice_doctype": doc.doctype,
			"return_invoice": doc.name,
			"original_invoice": doc.get("return_against"),
		}
	).insert(ignore_permissions=True)
	frappe.msgprint(
		_("M-Pesa refund of {0} is pending. An accountant must send it back and mark it Refunded.").format(
			frappe.format_value(refund, {"fieldtype": "Currency"})
		),
		indicator="orange",
		alert=True,
	)


def on_cancel(doc, method=None):
	if doc.get("is_return"):
		for name in frappe.get_all(
			"Mpesa Refund", filters={"return_invoice": doc.name, "status": "Pending"}, pluck="name"
		):
			frappe.db.set_value("Mpesa Refund", name, "status", "Cancelled")
		return
	for name in frappe.get_all(
		"Mpesa Till Payment",
		filters={"against_doctype": doc.doctype, "against_invoice": doc.name, "status": "Claimed"},
		pluck="name",
	):
		frappe.db.set_value(
			"Mpesa Till Payment",
			name,
			{"status": "Unclaimed", "against_doctype": None, "against_invoice": None, "claimed_by": None, "claimed_on": None},
		)
