"""POSNext's hourly branding monitor writes "BrainWise Branding - Missing Signature" to the Error Log every hour on a
site whose *BrainWise Branding* settings were never saved (a fresh install). Saving them once creates the signature;
nothing else changes (no protected field is touched, so POSNext asks for no master key)."""


def ensure_branding_signature(frappe=None) -> bool:
	"""Save BrainWise Branding once when it is enabled and has no signature. Returns True when it saved."""
	if frappe is None:
		import frappe
	if not frappe.db.exists("DocType", "BrainWise Branding"):
		return False
	doc = frappe.get_single("BrainWise Branding")
	if not doc.get("enabled") or doc.get("encrypted_signature"):
		return False
	try:
		doc.save(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="Supermarket KE: could not sign POSNext branding")
		return False
	return True
