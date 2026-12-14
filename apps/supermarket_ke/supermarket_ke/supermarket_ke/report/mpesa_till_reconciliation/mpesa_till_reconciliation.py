"""M-Pesa Till Reconciliation: money received on a till vs M-Pesa recorded on sales."""

import frappe
from frappe import _
from frappe.utils import flt, get_datetime, getdate, now_datetime


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start = get_datetime(filters.from_datetime or getdate())
	end = get_datetime(filters.to_datetime or now_datetime())
	tills = [filters.mpesa_till] if filters.mpesa_till else frappe.get_all("Mpesa Till", pluck="name")

	columns = [
		{"label": _("Time"), "fieldname": "trans_time", "fieldtype": "Datetime", "width": 160},
		{"label": _("M-Pesa Receipt"), "fieldname": "trans_id", "fieldtype": "Link", "options": "Mpesa Till Payment", "width": 140},
		{"label": _("Till"), "fieldname": "mpesa_till", "fieldtype": "Link", "options": "Mpesa Till", "width": 110},
		{"label": _("Payer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 140},
		{"label": _("Phone"), "fieldname": "msisdn", "fieldtype": "Data", "width": 130},
		{"label": _("Source"), "fieldname": "source", "fieldtype": "Data", "width": 70},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "width": 120},
		{"label": _("Sale"), "fieldname": "against_invoice", "fieldtype": "Dynamic Link", "options": "against_doctype", "width": 170},
		{"label": _("Sale Type"), "fieldname": "against_doctype", "fieldtype": "Data", "hidden": 1},
		{"label": _("Cashier"), "fieldname": "claimed_by", "fieldtype": "Link", "options": "User", "width": 160},
	]
	if not tills:
		return columns, []

	pay_filters = {"mpesa_till": ["in", tills], "trans_time": ["between", [start, end]]}
	if filters.status:
		pay_filters["status"] = filters.status
	rows = frappe.get_all(
		"Mpesa Till Payment",
		filters=pay_filters,
		fields=["trans_time", "name as trans_id", "mpesa_till", "customer_name", "msisdn", "source", "status",
				"amount", "against_doctype", "against_invoice", "claimed_by"],
		order_by="trans_time asc",
	)

	totals = {"Unclaimed": 0.0, "Claimed": 0.0, "Ignored": 0.0}
	all_rows = frappe.get_all(
		"Mpesa Till Payment",
		filters={"mpesa_till": ["in", tills], "trans_time": ["between", [start, end]]},
		fields=["status", "amount"],
	)
	for r in all_rows:
		totals[r.status] = totals.get(r.status, 0.0) + flt(r.amount)
	received = sum(totals.values())

	modes = list({frappe.db.get_value("Mpesa Till", t, "mode_of_payment") for t in tills} - {None})
	profiles = frappe.get_all("POS Profile", filters={"mpesa_till": ["in", tills]}, pluck="name")
	on_sales = 0.0
	if modes and profiles:
		for doctype in ("Sales Invoice", "POS Invoice"):
			res = frappe.db.sql(
				f"""select coalesce(sum(p.amount), 0)
				from `tab{doctype}` inv join `tabSales Invoice Payment` p on p.parent = inv.name and p.parenttype = %(dt)s
				where inv.docstatus = 1 and inv.is_return = 0 and inv.pos_profile in %(profiles)s
					and p.mode_of_payment in %(modes)s
					and timestamp(inv.posting_date, inv.posting_time) between %(start)s and %(end)s
					{"and inv.is_consolidated = 0" if doctype == "Sales Invoice" else ""}""",
				{"dt": doctype, "profiles": profiles, "modes": modes, "start": start, "end": end},
			)
			on_sales += flt(res[0][0])
	unbacked = on_sales - totals["Claimed"]

	refunds_pending = flt(
		frappe.db.sql(
			"""select coalesce(sum(amount), 0) from `tabMpesa Refund`
			where status = 'Pending' and mpesa_till in %s""",
			(tuple(tills),),
		)[0][0]
	)

	summary = [
		{"label": _("Received on till"), "value": received, "datatype": "Currency", "indicator": "Blue"},
		{"label": _("Used on sales"), "value": totals["Claimed"], "datatype": "Currency", "indicator": "Green"},
		{"label": _("Not yet used"), "value": totals["Unclaimed"], "datatype": "Currency",
		 "indicator": "Orange" if totals["Unclaimed"] else "Green"},
		{"label": _("M-Pesa on sales"), "value": on_sales, "datatype": "Currency", "indicator": "Blue"},
		{"label": _("M-Pesa on sales without a receipt"), "value": unbacked, "datatype": "Currency",
		 "indicator": "Red" if abs(unbacked) > 0.01 else "Green"},
		{"label": _("Refunds pending (all dates)"), "value": refunds_pending, "datatype": "Currency",
		 "indicator": "Orange" if refunds_pending else "Green"},
	]
	return columns, rows, None, None, summary
