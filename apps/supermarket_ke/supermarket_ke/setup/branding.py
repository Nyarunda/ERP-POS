"""POSNext's hourly branding monitor writes "BrainWise Branding - Missing Signature" to the Error Log every hour on a
site whose *BrainWise Branding* settings were never stored (a fresh install keeps only the defaults in memory).

A normal save does not work there: POSNext compares each protected field with the stored value, finds none stored,
and refuses the save without its master key. So the signature is made with POSNext's own `generate_signature()` and
stored with the default values the settings already show; nothing the site displays or enforces changes."""

PROTECTED = ("enabled", "brand_text", "brand_name", "brand_url", "check_interval")


def ensure_branding_signature(frappe=None) -> bool:
	"""Store BrainWise Branding's signature when it is enabled and has none. Returns True when it did."""
	if frappe is None:
		import frappe
		import frappe.utils.password  # noqa: F401  (loads frappe.utils.password)
	if not frappe.db.exists("DocType", "BrainWise Branding"):
		return False
	doc = frappe.get_single("BrainWise Branding")
	if not doc.get("enabled") or doc.get("encrypted_signature"):
		return False
	try:
		doc.generate_signature()  # sets encryption_key (when missing) and encrypted_signature
		values = {f: doc.get(f) for f in PROTECTED}
		values["encrypted_signature"] = doc.encrypted_signature
		values["encryption_key"] = "*" * len(doc.encryption_key)  # a Password field: the table keeps a mask
		frappe.db.set_single_value("BrainWise Branding", values)
		frappe.utils.password.set_encrypted_password(
			"BrainWise Branding", "BrainWise Branding", doc.encryption_key, "encryption_key"
		)
	except Exception:
		frappe.log_error(title="Supermarket KE: could not sign POSNext branding")
		return False
	return True
