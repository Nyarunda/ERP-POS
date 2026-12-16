"""The shop's own first administrator, created when the Control Center builds the shop's site.

The Control Center (platform/pos_control, welcome.py) runs `create` on the new site with bench execute and emails
the returned link to the shop's contact: they set their own password, so no password travels by email. Running it
again gives a fresh link.
"""

import frappe
from frappe.utils import cint, validate_email_address

# The owner runs the shop: setup, accounts, stock, and can use the till. Roles that do not exist are skipped.
ROLES = ["System Manager", "Accounts Manager", "Stock Manager", "Sales Manager", "Item Manager",
         "Nexus POS Manager", "POSNext Cashier"]
LINK_HOURS = 24  # Frappe's default for password links is 20 minutes: too short for a welcome email


def create(email, full_name=None):
	"""Create (or reuse) the user, give them the owner roles, and return a one-time set-password link."""
	email = (email or "").strip().lower()
	if not validate_email_address(email):
		frappe.throw(f"{email} is not an email address")
	# nosemgrep  (bench execute on the shop's own site runs as Administrator by design)
	frappe.set_user("Administrator")
	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
	else:
		first, _, last = (full_name or "Shop Owner").partition(" ")
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": last,
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		)
		user.insert(ignore_permissions=True)
	missing = [r for r in ROLES if r not in {row.role for row in user.roles} and frappe.db.exists("Role", r)]
	if missing:
		user.add_roles(*missing)
	if not user.enabled:
		user.enabled = 1
		user.save(ignore_permissions=True)
	seconds = LINK_HOURS * 3600
	if cint(frappe.get_system_settings("reset_password_link_expiry_duration")) < seconds:
		frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", seconds)
		# or the old 20 minutes is still read, here and where the link is checked
		frappe.clear_document_cache("System Settings", "System Settings")
		if hasattr(frappe.local, "system_settings"):
			del frappe.local.system_settings
	link = user._reset_password(send_email=False)
	frappe.db.commit()  # nosemgrep  (bench execute: the user and link must be saved before the command exits)
	return {"user": user.name, "link": link, "hours": LINK_HOURS}
