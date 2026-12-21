"""Item VAT rates for the till screen.

ERPNext applies an Item Tax Template (Kenya VAT 16% / Zero Rated / Exempt) per item on the invoice, but the POSNext
screen worked out VAT at the POS Profile's single rate for every line, so an exempt item (meat, vegetables) showed
16% VAT on screen while the invoice had none. The till asks once per shift for the rates below and uses them per line.

`pick_rates` is pure (no frappe) so its rules are unit-tested: for each item or item group the template row valid today
wins, a row for the till's tax category before one with none, then the latest "valid from"."""

from datetime import date


def pick_rates(links, template_rates, tax_category="", today=None):
	"""links: Item Tax rows as dicts (parent, parenttype, item_tax_template, tax_category, valid_from).
	template_rates: {template: {account: rate}} for the company's templates.
	Returns {"items": {item_code: {account: rate}}, "groups": {item_group: {account: rate}}}."""
	today = today or date.today()
	best = {}
	for row in links:
		template = row.get("item_tax_template")
		if template not in template_rates:
			continue
		valid_from = row.get("valid_from")
		if valid_from and _as_date(valid_from) > today:
			continue
		category = row.get("tax_category") or ""
		if category and category != (tax_category or ""):
			continue
		key = (row.get("parenttype"), row.get("parent"))
		rank = (1 if category else 0, _as_date(valid_from) if valid_from else date.min)
		if key not in best or rank > best[key][0]:
			best[key] = (rank, template)
	out = {"items": {}, "groups": {}}
	for (parenttype, parent), (_rank, template) in best.items():
		bucket = "items" if parenttype == "Item" else "groups" if parenttype == "Item Group" else None
		if bucket:
			out[bucket][parent] = dict(template_rates[template])
	return out


def _as_date(value):
	if isinstance(value, date):
		return value
	return date.fromisoformat(str(value)[:10])


def item_tax_rates(pos_profile):
	import frappe
	from frappe.utils import getdate, nowdate

	from supermarket_ke.till.pos import require_profile_access

	require_profile_access(pos_profile)
	company, tax_category = frappe.db.get_value("POS Profile", pos_profile, ["company", "tax_category"])
	filters = {"company": company}
	if frappe.get_meta("Item Tax Template").has_field("disabled"):
		filters["disabled"] = 0
	templates = frappe.get_all("Item Tax Template", filters=filters, pluck="name")
	if not templates:
		return {"items": {}, "groups": {}}
	template_rates = {t: {} for t in templates}
	for row in frappe.get_all(
		"Item Tax Template Detail",
		filters={"parenttype": "Item Tax Template", "parent": ["in", templates]},
		fields=["parent", "tax_type", "tax_rate"],
	):
		template_rates[row.parent][row.tax_type] = row.tax_rate
	links = frappe.get_all(
		"Item Tax",
		filters={"parenttype": ["in", ["Item", "Item Group"]], "item_tax_template": ["in", templates]},
		fields=["parent", "parenttype", "item_tax_template", "tax_category", "valid_from"],
	)
	return pick_rates(links, template_rates, tax_category or "", getdate(nowdate()))
