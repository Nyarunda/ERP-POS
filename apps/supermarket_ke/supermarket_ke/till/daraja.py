"""Minimal Safaricom Daraja client: OAuth, C2B URL registration, STK push."""

import base64
import re

import frappe
import requests
from frappe import _
from frappe.utils import get_url, now_datetime

BASE_URLS = {
	"Sandbox": "https://sandbox.safaricom.co.ke",
	"Production": "https://api.safaricom.co.ke",
}

# Callback paths deliberately avoid words Safaricom blocks (mpesa, safaricom, exe, cmd, sql, query)
CALLBACK_METHODS = {
	"c2b_validate": "supermarket_ke.till.callbacks.c2b_validate",
	"c2b_confirm": "supermarket_ke.till.callbacks.c2b_confirm",
	"stk_result": "supermarket_ke.till.callbacks.stk_result",
}


def _base(till):
	return BASE_URLS.get(till.environment or "Sandbox", BASE_URLS["Sandbox"])


def callback_url(till, kind):
	base = (till.callback_base_url or get_url()).rstrip("/")
	return f"{base}/api/method/{CALLBACK_METHODS[kind]}?t={till.callback_token}"


def normalize_phone(phone: str) -> str:
	digits = re.sub(r"\D", "", phone or "")
	if digits.startswith("0") and len(digits) == 10:
		digits = "254" + digits[1:]
	elif len(digits) == 9 and digits[0] in "17":
		digits = "254" + digits
	if not re.fullmatch(r"254[17]\d{8}", digits):
		frappe.throw(_("Enter a valid Safaricom number, e.g. 0712 345 678"))
	return digits


def get_token(till, force=False):
	key = f"supermarket_ke:daraja_token:{till.name}:{till.environment}"
	cache = frappe.cache()
	if not force:
		token = cache.get_value(key)
		if token:
			return token
	if not till.consumer_key:
		frappe.throw(_("Set the Daraja Consumer Key on till {0}").format(till.name))
	resp = requests.get(
		_base(till) + "/oauth/v1/generate",
		params={"grant_type": "client_credentials"},
		auth=(till.consumer_key, till.get_password("consumer_secret")),
		timeout=20,
	)
	if resp.status_code != 200:
		frappe.throw(_("Daraja login failed ({0}): {1}").format(resp.status_code, resp.text[:300]))
	data = resp.json()
	token = data["access_token"]
	cache.set_value(key, token, expires_in_sec=max(int(data.get("expires_in", 3599)) - 60, 60))
	return token


def _post(till, path, body):
	resp = requests.post(
		_base(till) + path,
		json=body,
		headers={"Authorization": "Bearer " + get_token(till)},
		timeout=30,
	)
	try:
		data = resp.json()
	except ValueError:
		data = {"raw": resp.text[:500]}
	if resp.status_code >= 400:
		message = data.get("errorMessage") or data.get("ResponseDescription") or data
		frappe.throw(_("M-Pesa request failed ({0}): {1}").format(resp.status_code, message))
	return data


def register_c2b_urls(till):
	version = till.c2b_api_version or "v2"
	return _post(
		till,
		f"/mpesa/c2b/{version}/registerurl",
		{
			"ShortCode": till.business_shortcode,
			"ResponseType": "Completed",
			"ConfirmationURL": callback_url(till, "c2b_confirm"),
			"ValidationURL": callback_url(till, "c2b_validate"),
		},
	)


def stk_push(till, phone, amount, reference=None):
	passkey = till.get_password("passkey", raise_exception=False)
	if not passkey:
		frappe.throw(_("Set the Lipa na M-Pesa passkey on till {0} to use STK push").format(till.name))
	timestamp = now_datetime().strftime("%Y%m%d%H%M%S")
	password = base64.b64encode(f"{till.business_shortcode}{passkey}{timestamp}".encode()).decode()
	buy_goods = till.transaction_type == "CustomerBuyGoodsOnline"
	return _post(
		till,
		"/mpesa/stkpush/v1/processrequest",
		{
			"BusinessShortCode": till.business_shortcode,
			"Password": password,
			"Timestamp": timestamp,
			"TransactionType": till.transaction_type,
			"Amount": int(amount),
			"PartyA": phone,
			"PartyB": (till.till_number if buy_goods else till.business_shortcode),
			"PhoneNumber": phone,
			"CallBackURL": callback_url(till, "stk_result"),
			"AccountReference": (reference or till.account_reference or "POS")[:12],
			"TransactionDesc": "POS sale",
		},
	)


SANDBOX_TEST_MSISDN = "254708374149"  # Safaricom's documented sandbox test number


def simulate_c2b(till, amount, msisdn=None, bill_ref="TEST"):
	"""Sandbox only: ask Safaricom to send a C2B payment to this till's callback URL."""
	if till.environment != "Sandbox":
		frappe.throw(_("Simulation only works on a Sandbox till"))
	version = till.c2b_api_version or "v2"
	return _post(
		till,
		f"/mpesa/c2b/{version}/simulate",
		{
			"ShortCode": till.business_shortcode,
			"CommandID": till.transaction_type,
			"Amount": int(amount),
			"Msisdn": msisdn or SANDBOX_TEST_MSISDN,
			"BillRefNumber": bill_ref if till.transaction_type == "CustomerPayBillOnline" else "",
		},
	)
