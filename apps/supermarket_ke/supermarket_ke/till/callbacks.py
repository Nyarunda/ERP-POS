"""Public endpoints Safaricom calls. Each till has a secret token in its URL."""

import json

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime
from werkzeug.wrappers import Response


def _json_response(payload, status=200):
	return Response(json.dumps(payload), status=status, mimetype="application/json")


def _payload():
	data = None
	try:
		data = frappe.request.get_json(silent=True)
	except Exception:
		data = None
	if not data:
		data = dict(frappe.local.form_dict)
		data.pop("cmd", None)
		data.pop("t", None)
	return data or {}


def _till_from_token(token):
	# Safaricom posts JSON; Frappe then builds form_dict from the body only, so read ?t= from the URL too
	token = token or (frappe.request and frappe.request.args.get("t"))
	if not token:
		return None
	name = frappe.db.get_value("Mpesa Till", {"callback_token": token, "enabled": 1}, "name")
	return frappe.get_doc("Mpesa Till", name) if name else None


def _parse_time(value):
	value = str(value or "").strip()
	if len(value) == 14 and value.isdigit():
		return get_datetime(f"{value[:4]}-{value[4:6]}-{value[6:8]} {value[8:10]}:{value[10:12]}:{value[12:14]}")
	return now_datetime()


def record_payment(till, trans_id, amount, trans_time, source, msisdn=None, customer_name=None,
	bill_ref=None, checkout_request_id=None, raw=None):
	"""Insert a till payment once. STK payments to a till can also arrive as a C2B confirmation;
	the M-Pesa receipt number is the primary key, so the second one just fills gaps."""
	trans_id = (trans_id or "").strip().upper()
	if not trans_id:
		return None
	if frappe.db.exists("Mpesa Till Payment", trans_id):
		updates = {}
		existing = frappe.db.get_value(
			"Mpesa Till Payment", trans_id, ["checkout_request_id", "customer_name", "msisdn"], as_dict=True
		)
		if checkout_request_id and not existing.checkout_request_id:
			updates["checkout_request_id"] = checkout_request_id
		if customer_name and not existing.customer_name:
			updates["customer_name"] = customer_name
		if msisdn and not existing.msisdn:
			updates["msisdn"] = msisdn
		if updates:
			frappe.db.set_value("Mpesa Till Payment", trans_id, updates)
		return trans_id

	doc = frappe.get_doc(
		{
			"doctype": "Mpesa Till Payment",
			"trans_id": trans_id,
			"mpesa_till": till.name,
			"source": source,
			"amount": flt(amount),
			"trans_time": trans_time,
			"msisdn": msisdn,
			"customer_name": customer_name,
			"bill_ref": bill_ref,
			"checkout_request_id": checkout_request_id,
			"status": "Unclaimed",
			"raw_payload": json.dumps(raw or {}, indent=1, default=str),
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.publish_realtime(
		"ske_till_payment",
		{"till": till.name, "trans_id": trans_id, "amount": flt(amount)},
		after_commit=True,
	)
	return trans_id


@frappe.whitelist(allow_guest=True, methods=["POST"])
def c2b_validate(t=None, **kwargs):
	till = _till_from_token(t)
	if not till:
		return _json_response({"ResultCode": "C2B00016", "ResultDesc": "Rejected"})
	return _json_response({"ResultCode": "0", "ResultDesc": "Accepted"})


@frappe.whitelist(allow_guest=True, methods=["POST"])
def c2b_confirm(t=None, **kwargs):
	till = _till_from_token(t)
	if not till:
		return _json_response({"ResultCode": 1, "ResultDesc": "Unknown till"}, status=403)
	d = _payload()
	try:
		name = " ".join(filter(None, [d.get("FirstName"), d.get("MiddleName"), d.get("LastName")])).strip()
		record_payment(
			till,
			trans_id=d.get("TransID"),
			amount=d.get("TransAmount"),
			trans_time=_parse_time(d.get("TransTime")),
			source="C2B",
			msisdn=str(d.get("MSISDN") or ""),
			customer_name=name or None,
			bill_ref=d.get("BillRefNumber"),
			raw=d,
		)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="M-Pesa C2B confirmation failed", message=frappe.get_traceback() + "\n" + json.dumps(d, default=str))
	# Always acknowledge so Safaricom does not keep retrying; failures are in Error Log
	return _json_response({"ResultCode": 0, "ResultDesc": "Success"})


@frappe.whitelist(allow_guest=True, methods=["POST"])
def stk_result(t=None, **kwargs):
	till = _till_from_token(t)
	if not till:
		return _json_response({"ResultCode": 1, "ResultDesc": "Unknown till"}, status=403)
	d = _payload()
	try:
		cb = (d.get("Body") or {}).get("stkCallback") or {}
		checkout_id = cb.get("CheckoutRequestID")
		if not checkout_id or not frappe.db.exists("Mpesa STK Request", checkout_id):
			return _json_response({"ResultCode": 0, "ResultDesc": "Ignored"})
		req = frappe.get_doc("Mpesa STK Request", checkout_id)
		if req.mpesa_till != till.name:
			return _json_response({"ResultCode": 1, "ResultDesc": "Till mismatch"}, status=403)

		code = cint(cb.get("ResultCode"))
		req.result_code = str(cb.get("ResultCode"))
		req.result_desc = cb.get("ResultDesc")
		if code == 0:
			items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
			trans_id = record_payment(
				till,
				trans_id=items.get("MpesaReceiptNumber"),
				amount=items.get("Amount") or req.amount,
				trans_time=_parse_time(items.get("TransactionDate")),
				source="STK",
				msisdn=str(items.get("PhoneNumber") or req.phone or ""),
				checkout_request_id=checkout_id,
				raw=d,
			)
			req.status = "Success"
			req.trans_id = trans_id
		else:
			req.status = "Cancelled" if code == 1032 else "Failed"
		req.save(ignore_permissions=True)
		frappe.publish_realtime(
			"ske_stk_update",
			{"checkout_request_id": checkout_id, "status": req.status, "trans_id": req.trans_id},
			user=req.requested_by,
			after_commit=True,
		)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="M-Pesa STK callback failed", message=frappe.get_traceback() + "\n" + json.dumps(d, default=str))
	return _json_response({"ResultCode": 0, "ResultDesc": "Success"})
