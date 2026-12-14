import frappe
from frappe import _
from frappe.model.document import Document


class SupermarketPOSSettings(Document):
	def validate(self):
		seen = set()
		for rule in self.scale_rules:
			prefix = (rule.prefix or "").strip()
			if not prefix.isdigit():
				frappe.throw(_("Row {0}: prefix must be digits only").format(rule.idx))
			rule.prefix = prefix
			length = rule.total_length or 13
			for start, size, label in (
				(rule.plu_start, rule.plu_length, _("PLU")),
				(rule.value_start, rule.value_length, _("Value")),
			):
				if not start or not size or start < 1 or start + size - 1 > length:
					frappe.throw(_("Row {0}: {1} position does not fit inside a {2}-digit barcode").format(rule.idx, label, length))
			if rule.enabled:
				key = (prefix, length)
				if key in seen:
					frappe.throw(_("Row {0}: prefix {1} is already used by another enabled rule").format(rule.idx, prefix))
				seen.add(key)
