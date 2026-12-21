"""Whitelisted methods used by the Point of Sale screen."""

import math

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, now_datetime

from supermarket_ke.till import daraja


def _require_pos_user():
	if not (
		frappe.has_permission("Sales Invoice", "create") or frappe.has_permission("POS Invoice", "create")
	):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def require_profile_access(pos_profile):
	"""The user may sell and may use this till (POS Profile).

	A profile that lists users (POS Profile > Applicable for Users) is only for them; one that lists nobody is open to
	every seller, as in ERPNext. System Managers may use any till."""
	_require_pos_user()
	if not pos_profile or not frappe.db.exists("POS Profile", pos_profile):
		frappe.throw(_("POS Profile {0} not found").format(pos_profile or ""), frappe.PermissionError)
	if frappe.db.get_value("POS Profile", pos_profile, "disabled"):
		frappe.throw(_("POS Profile {0} is disabled").format(pos_profile), frappe.PermissionError)
	if "System Manager" in frappe.get_roles():
		return
	users = frappe.get_all(
		"POS Profile User", filters={"parent": pos_profile, "parenttype": "POS Profile"}, pluck="user"
	)
	if users and frappe.session.user not in users:
		frappe.throw(_("You are not assigned to the till {0}").format(pos_profile), frappe.PermissionError)


# STK prompts: at most this many per phone number, and per cashier, in the window (seconds)
STK_LIMITS = (("phone", 3, 120), ("user", 15, 600))


def _stk_rate_limit(phone):
	cache = frappe.cache()
	for kind, limit, window in STK_LIMITS:
		who = phone if kind == "phone" else frappe.session.user
		key = f"{frappe.local.site}:ske_stk:{kind}:{who}"
		count = cache.incr(key)
		if count == 1:
			cache.expire(key, window)
		if count > limit:
			frappe.throw(
				_("Too many M-Pesa prompts to this number. Wait {0} minutes, or let the customer pay to the till.").format(window // 60)
				if kind == "phone"
				else _("Too many M-Pesa prompts from this till. Wait {0} minutes.").format(window // 60),
				title=_("Please wait"),
			)


def _till_for_profile(pos_profile):
	till_name = frappe.db.get_value("POS Profile", pos_profile, "mpesa_till") if pos_profile else None
	if not till_name:
		return None
	till = frappe.get_cached_doc("Mpesa Till", till_name)
	return till if till.enabled else None


@frappe.whitelist()
def get_pos_bootstrap(pos_profile=None):
	if pos_profile:
		require_profile_access(pos_profile)
	else:
		_require_pos_user()
	from supermarket_ke.scale import get_scale_config

	settings = frappe.get_cached_doc("Supermarket POS Settings")
	till = _till_for_profile(pos_profile)
	has_etims = frappe.get_meta("Sales Invoice").has_field("custom_successfully_submitted")
	return {
		"scale": get_scale_config(),
		"etims": {
			"installed": int(has_etims),
			"wait": int(has_etims and settings.wait_for_etims),
			"wait_seconds": cint(settings.etims_wait_seconds) or 8,
		},
		"till": (
			{
				"name": till.name,
				"mode_of_payment": till.mode_of_payment,
				"stk": int(bool(till.get_password("passkey", raise_exception=False))),
				"enforce": int(till.enforce_receipts),
				"till_number": till.till_number or till.business_shortcode,
			}
			if till
			else None
		),
	}


@frappe.whitelist()
def get_unclaimed_payments(pos_profile, search=None, include=None):
	"""Recent unclaimed payments on this profile's till, newest first.
	`include` lists receipts already picked on the current sale so they stay visible."""
	require_profile_access(pos_profile)
	till = _till_for_profile(pos_profile)
	if not till:
		return []
	since = add_to_date(now_datetime(), minutes=-(cint(till.claim_window_minutes) or 120))
	fields = ["name as trans_id", "amount", "trans_time", "customer_name", "msisdn", "source", "status"]
	filters = {"mpesa_till": till.name, "status": "Unclaimed", "trans_time": [">=", since]}
	or_filters = None
	search = (search or "").strip()
	if search:
		like = f"%{search}%"
		or_filters = {"name": ["like", like], "customer_name": ["like", like], "msisdn": ["like", like]}
		if flt(search):
			or_filters["amount"] = flt(search)
	rows = frappe.get_all(
		"Mpesa Till Payment",
		filters=filters,
		or_filters=or_filters,
		fields=fields,
		order_by="trans_time desc",
		limit_page_length=60,
		ignore_permissions=True,
	)
	include = [c.strip().upper() for c in (include or "").replace(",", " ").split() if c.strip()]
	have = {r.trans_id for r in rows}
	missing = [c for c in include if c not in have]
	if missing:
		rows = (
			frappe.get_all(
				"Mpesa Till Payment",
				filters={"name": ["in", missing], "mpesa_till": till.name},
				fields=fields,
				ignore_permissions=True,
			)
			+ rows
		)
	return rows


@frappe.whitelist()
def send_stk_push(pos_profile, phone, amount, reference=None):
	require_profile_access(pos_profile)
	till = _till_for_profile(pos_profile)
	if not till:
		frappe.throw(_("No M-Pesa till is linked to POS Profile {0}").format(pos_profile))
	amount = math.ceil(flt(amount))  # M-Pesa only takes whole shillings
	if amount < 1:
		frappe.throw(_("Amount must be at least KES 1"))
	phone = daraja.normalize_phone(phone)
	_stk_rate_limit(phone)
	resp = daraja.stk_push(till, phone, amount, reference)
	if str(resp.get("ResponseCode")) != "0":
		frappe.throw(resp.get("ResponseDescription") or resp.get("errorMessage") or _("STK push was not accepted"))
	req = frappe.get_doc(
		{
			"doctype": "Mpesa STK Request",
			"checkout_request_id": resp.get("CheckoutRequestID"),
			"merchant_request_id": resp.get("MerchantRequestID"),
			"mpesa_till": till.name,
			"pos_profile": pos_profile,
			"phone": phone,
			"amount": amount,
			"status": "Pending",
			"requested_by": frappe.session.user,
		}
	)
	req.insert(ignore_permissions=True)
	return {"checkout_request_id": req.name, "amount": amount, "phone": phone, "message": resp.get("CustomerMessage")}


@frappe.whitelist()
def get_stk_status(checkout_request_id):
	_require_pos_user()
	req = frappe.db.get_value("Mpesa STK Request", checkout_request_id, ["requested_by", "pos_profile"], as_dict=True)
	if not req:
		return None
	if req.requested_by != frappe.session.user:
		require_profile_access(req.pos_profile)
	return frappe.db.get_value(
		"Mpesa STK Request",
		checkout_request_id,
		["status", "result_desc", "trans_id", "amount"],
		as_dict=True,
	)


def expire_stale_stk_requests():
	"""Hourly: STK requests with no answer after 10 minutes become "No Callback", not Failed: a missing callback does
	not prove the customer did not pay. If they did, the payment also reaches the till as a C2B confirmation."""
	cutoff = add_to_date(now_datetime(), minutes=-10)
	frappe.db.sql(
		"""update `tabMpesa STK Request` set status='No Callback',
		result_desc='No answer from Safaricom. Check the till payments or the M-Pesa statement before asking the customer to pay again.'
		where status='Pending' and creation < %s""",
		cutoff,
	)


@frappe.whitelist()
def item_tax_rates(pos_profile):
	"""VAT rate per item (and item group) from Item Tax Templates, for the till's on-screen VAT. See till/tax_rates.py."""
	from supermarket_ke.till import tax_rates

	return tax_rates.item_tax_rates(pos_profile)
