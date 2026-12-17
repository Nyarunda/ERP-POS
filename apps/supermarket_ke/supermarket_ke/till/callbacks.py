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


def caller_ip(till):
	"""The address that connected to our own proxy chain.

	X-Forwarded-For's first entry can be forged by the caller, so count back from the
	end by the number of proxies we run (proxy_hops: 1 = Docker nginx only)."""
	request = frappe.request
	hops = max(cint(till.get("proxy_hops") or 1), 1)
	forwarded = [p.strip() for p in (request.headers.get("X-Forwarded-For") or "").split(",") if p.strip()]
	if len(forwarded) >= hops:
		return forwarded[-hops]
	return request.remote_addr or ""


def ip_allowed(ip, allowed_text):
	import ipaddress

	try:
		addr = ipaddress.ip_address(ip)
	except ValueError:
		return False
	for line in (allowed_text or "").replace(",", "\n").splitlines():
		line = line.strip()
		if not line:
			continue
		try:
			if addr in ipaddress.ip_network(line, strict=False):
				return True
		except ValueError:
			continue
	return False


def _ip_check_fails(till, endpoint):
	"""True when the request must be rejected."""
	mode = till.get("callback_ip_check") or "Off"
	if mode == "Off":
		return False
	ip = caller_ip(till)
	if ip_allowed(ip, till.callback_allowed_ips):
		return False
	frappe.log_error(
		title=f"M-Pesa callback from unexpected IP {ip}",
		message=f"Till {till.name}, endpoint {endpoint}, mode {mode}. Add the IP to the till's allowed list if it is Safaricom.",
	)
	return mode == "Block"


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
	if not till or _ip_check_fails(till, "c2b_validate"):
		return _json_response({"ResultCode": "C2B00016", "ResultDesc": "Rejected"})
	return _json_response({"ResultCode": "0", "ResultDesc": "Accepted"})


# ---------------------------------------------------------------------------------------------- callback inbox
# Every callback is saved as received (Mpesa Callback Log) and committed BEFORE it is processed. Processing runs in a
# savepoint: if it fails, the raw callback stays, marked Failed with the error, and retry_pending() tries it again
# every 5 minutes. Safaricom gets its acknowledgement once the callback is safely stored, so a bug or a database
# hiccup can delay a payment showing on the till but can never lose it.

MAX_ATTEMPTS = 10


def receive(till, callback_type, payload, reference=None):
	"""Store a callback exactly as received. Returns the log's name (the caller commits)."""
	return frappe.get_doc(
		{
			"doctype": "Mpesa Callback Log",
			"callback_type": callback_type,
			"mpesa_till": till.name,
			"reference": (reference or "")[:140] or None,
			"status": "Received",
			"payload": json.dumps(payload or {}, indent=1, default=str),
		}
	).insert(ignore_permissions=True).name


def _amount(value):
	"""M-Pesa amounts are positive numbers; anything else is kept as Failed for someone to look at, never saved as 0."""
	try:
		amount = float(str(value).replace(",", ""))
	except (TypeError, ValueError):
		raise ValueError(f"Amount {value!r} is not a number") from None
	if amount <= 0:
		raise ValueError(f"Amount {value!r} is not positive")
	return amount


def _process_c2b(till, d):
	_amount(d.get("TransAmount"))
	name = " ".join(filter(None, [d.get("FirstName"), d.get("MiddleName"), d.get("LastName")])).strip()
	trans_id = record_payment(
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
	if not trans_id:
		return "Ignored", "No TransID in the callback"
	return "Processed", None


def _process_stk(till, d):
	cb = (d.get("Body") or {}).get("stkCallback") or {}
	checkout_id = cb.get("CheckoutRequestID")
	code = cint(cb.get("ResultCode"))
	items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
	req = frappe.get_doc("Mpesa STK Request", checkout_id) if checkout_id and frappe.db.exists("Mpesa STK Request", checkout_id) else None
	if req and req.mpesa_till != till.name:
		return "Ignored", f"STK request {checkout_id} belongs to till {req.mpesa_till}, not {till.name}"

	trans_id = None
	if code == 0:
		_amount(items.get("Amount") or (req.amount if req else None))
		# a successful payment is recorded even if its STK request is not (yet) saved: the money arrived
		trans_id = record_payment(
			till,
			trans_id=items.get("MpesaReceiptNumber"),
			amount=items.get("Amount") or (req.amount if req else 0),
			trans_time=_parse_time(items.get("TransactionDate")),
			source="STK",
			msisdn=str(items.get("PhoneNumber") or (req.phone if req else "") or ""),
			checkout_request_id=checkout_id,
			raw=d,
		)
		if not trans_id:
			raise ValueError("Successful STK callback without MpesaReceiptNumber")
	if not req:
		return ("Processed", f"No STK request {checkout_id} on this site; payment {trans_id} recorded") if trans_id else (
			"Ignored", f"No STK request {checkout_id} on this site (result {code})")

	req.result_code = str(cb.get("ResultCode"))
	req.result_desc = cb.get("ResultDesc")
	if code == 0:
		req.status, req.trans_id = "Success", trans_id
	else:
		req.status = "Cancelled" if code == 1032 else "Failed"
	req.save(ignore_permissions=True)
	frappe.publish_realtime(
		"ske_stk_update",
		{"checkout_request_id": checkout_id, "status": req.status, "trans_id": req.trans_id},
		user=req.requested_by,
		after_commit=True,
	)
	return "Processed", None


PROCESSORS = {"C2B": _process_c2b, "STK": _process_stk}


def handle(log_name, commit=True):
	"""Process one stored callback. Never raises: a failure is kept on the log (status Failed) for a retry."""
	log = frappe.get_doc("Mpesa Callback Log", log_name)
	if log.status in ("Processed", "Ignored"):
		return log.status
	till = frappe.get_doc("Mpesa Till", log.mpesa_till)
	attempts = cint(log.attempts) + 1
	frappe.db.savepoint("ske_callback")
	try:
		status, note = PROCESSORS[log.callback_type](till, json.loads(log.payload or "{}"))
		frappe.db.set_value("Mpesa Callback Log", log.name, {
			"status": status, "attempts": attempts, "error": note, "processed_on": now_datetime()})
	except Exception:
		frappe.db.rollback(save_point="ske_callback")
		frappe.db.set_value("Mpesa Callback Log", log.name, {
			"status": "Failed", "attempts": attempts, "error": frappe.get_traceback()[-4000:]})
		status = "Failed"
		if attempts in (1, MAX_ATTEMPTS):
			frappe.log_error(title=f"M-Pesa {log.callback_type} callback {log.reference or log.name} failed "
								   f"(attempt {attempts}); kept in Mpesa Callback Log {log.name}")
		if attempts == MAX_ATTEMPTS:
			_alert(log, "stopped retrying")
	if commit:
		frappe.db.commit()  # nosemgrep  (guest callback / background job: save the outcome)
	return status


def _alert(log, what):
	"""Tell the accounts and system managers in the bell (and by email if they have notifications on)."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	users = {
		r.parent
		for r in frappe.get_all("Has Role", filters={"role": ("in", ["Accounts Manager", "System Manager"]),
													"parenttype": "User"}, fields=["parent"])
		if r.parent not in ("Administrator", "Guest")
	} or {"Administrator"}
	enqueue_create_notification(list(users), {
		"type": "Alert",
		"document_type": "Mpesa Callback Log",
		"document_name": log.name,
		"subject": f"M-Pesa callback {log.reference or log.name} could not be processed: {what}. "
				   "Open it, fix the cause, then use Retry Now.",
	})


def retry_pending():
	"""Every 5 minutes: process callbacks that failed, or were stored but never processed (e.g. the worker died)."""
	from frappe.utils import add_to_date

	cutoff = add_to_date(now_datetime(), minutes=-2)
	for name in frappe.get_all(
		"Mpesa Callback Log",
		filters={"status": ("in", ["Received", "Failed"]), "attempts": ("<", MAX_ATTEMPTS), "modified": ("<", cutoff)},
		pluck="name",
		order_by="creation asc",
		limit=200,
	):
		handle(name, commit=True)


def _receive_and_handle(till, callback_type, payload, reference):
	log = receive(till, callback_type, payload, reference)
	frappe.db.commit()  # nosemgrep  (the callback is safe before anything else happens)
	handle(log, commit=True)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def c2b_confirm(t=None, **kwargs):
	till = _till_from_token(t)
	if not till:
		return _json_response({"ResultCode": 1, "ResultDesc": "Unknown till"}, status=403)
	if _ip_check_fails(till, "callback"):
		frappe.db.commit()  # keep the Error Log entry
		return _json_response({"ResultCode": 1, "ResultDesc": "Forbidden"}, status=403)
	d = _payload()
	try:
		_receive_and_handle(till, "C2B", d, d.get("TransID"))
	except Exception:
		# could not even store it: do NOT acknowledge, so Safaricom sends it again
		frappe.db.rollback()
		frappe.log_error(title="M-Pesa C2B confirmation could not be stored",
						 message=frappe.get_traceback() + "\n" + json.dumps(d, default=str))
		return _json_response({"ResultCode": 1, "ResultDesc": "Temporary error, please retry"}, status=500)
	return _json_response({"ResultCode": 0, "ResultDesc": "Success"})


@frappe.whitelist(allow_guest=True, methods=["POST"])
def stk_result(t=None, **kwargs):
	till = _till_from_token(t)
	if not till:
		return _json_response({"ResultCode": 1, "ResultDesc": "Unknown till"}, status=403)
	if _ip_check_fails(till, "callback"):
		frappe.db.commit()  # keep the Error Log entry
		return _json_response({"ResultCode": 1, "ResultDesc": "Forbidden"}, status=403)
	d = _payload()
	cb = (d.get("Body") or {}).get("stkCallback") or {}
	try:
		_receive_and_handle(till, "STK", d, cb.get("CheckoutRequestID"))
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="M-Pesa STK callback could not be stored",
						 message=frappe.get_traceback() + "\n" + json.dumps(d, default=str))
		return _json_response({"ResultCode": 1, "ResultDesc": "Temporary error, please retry"}, status=500)
	return _json_response({"ResultCode": 0, "ResultDesc": "Success"})
