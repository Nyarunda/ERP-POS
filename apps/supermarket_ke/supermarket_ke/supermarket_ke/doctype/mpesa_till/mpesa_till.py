import frappe
from frappe import _
from frappe.model.document import Document

from supermarket_ke.till import daraja

BANNED_URL_WORDS = ("mpesa", "m-pesa", "safaricom", "exe", "exec", "cmd", "sql", "query")


class MpesaTill(Document):
	def validate(self):
		if not self.callback_token:
			self.callback_token = frappe.generate_hash(length=32)
		if self.callback_base_url:
			self.callback_base_url = self.callback_base_url.strip().rstrip("/")
			lowered = self.callback_base_url.lower()
			bad = [w for w in BANNED_URL_WORDS if w in lowered]
			if bad:
				frappe.throw(
					_("Safaricom rejects callback URLs containing: {0}. Use a different domain or sub-domain.").format(
						", ".join(bad)
					)
				)
			if self.environment == "Production" and not lowered.startswith("https://"):
				frappe.throw(_("Production callback URLs must use HTTPS"))
		if self.transaction_type == "CustomerBuyGoodsOnline" and not self.till_number:
			frappe.msgprint(_("Set the Till Number to use STK push for Buy Goods"), indicator="orange", alert=True)

	@frappe.whitelist()
	def get_callback_urls(self):
		return {kind: daraja.callback_url(self, kind) for kind in ("c2b_validate", "c2b_confirm", "stk_result")}

	@frappe.whitelist()
	def test_connection(self):
		frappe.only_for(("System Manager", "Accounts Manager"))
		daraja.get_token(self, force=True)
		return _("Connected to Daraja ({0})").format(self.environment)

	@frappe.whitelist()
	def regenerate_callback_token(self):
		frappe.only_for(("System Manager", "Accounts Manager"))
		self.callback_token = frappe.generate_hash(length=32)
		self.save()
		return _("New token saved. Click Register C2B URLs so Safaricom uses the new addresses.")

	@frappe.whitelist()
	def simulate_payment(self, amount=10):
		frappe.only_for(("System Manager", "Accounts Manager"))
		return daraja.simulate_c2b(self, amount)

	@frappe.whitelist()
	def register_c2b_urls(self):
		frappe.only_for(("System Manager", "Accounts Manager"))
		return daraja.register_c2b_urls(self)
