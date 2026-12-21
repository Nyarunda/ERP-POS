import unittest
from datetime import date

from supermarket_ke.till.tax_rates import pick_rates

VAT = "VAT Output 16% - DS"
RATES = {"Kenya VAT 16% - DS": {VAT: 16}, "Kenya VAT Exempt - DS": {VAT: 0}, "Kenya VAT Zero Rated - DS": {VAT: 0}}


def link(parent, template, parenttype="Item", category="", valid_from=None):
	return {"parent": parent, "parenttype": parenttype, "item_tax_template": template, "tax_category": category,
			"valid_from": valid_from}


class TestPickRates(unittest.TestCase):
	def test_item_and_group_rates(self):
		out = pick_rates([link("BEEF", "Kenya VAT Exempt - DS"), link("SOAP", "Kenya VAT 16% - DS"),
						  link("Produce", "Kenya VAT Exempt - DS", parenttype="Item Group")], RATES)
		self.assertEqual(out["items"]["BEEF"], {VAT: 0})
		self.assertEqual(out["items"]["SOAP"], {VAT: 16})
		self.assertEqual(out["groups"]["Produce"], {VAT: 0})

	def test_future_rows_ignored_latest_valid_wins(self):
		today = date(2026, 12, 21)
		out = pick_rates([link("SODA", "Kenya VAT 16% - DS", valid_from="2025-01-01"),
						  link("SODA", "Kenya VAT Zero Rated - DS", valid_from="2026-07-01"),
						  link("SODA", "Kenya VAT Exempt - DS", valid_from="2027-01-01")], RATES, today=today)
		self.assertEqual(out["items"]["SODA"], {VAT: 0})
		out = pick_rates([link("SODA", "Kenya VAT 16% - DS", valid_from="2025-01-01"),
						  link("SODA", "Kenya VAT Exempt - DS", valid_from="2027-01-01")], RATES, today=today)
		self.assertEqual(out["items"]["SODA"], {VAT: 16})

	def test_tax_category_preferred_other_categories_skipped(self):
		rows = [link("MILK", "Kenya VAT 16% - DS"), link("MILK", "Kenya VAT Zero Rated - DS", category="Retail"),
				link("MILK", "Kenya VAT Exempt - DS", category="Export")]
		self.assertEqual(pick_rates(rows, RATES, tax_category="Retail")["items"]["MILK"], {VAT: 0})
		self.assertEqual(pick_rates(rows, RATES)["items"]["MILK"], {VAT: 16})

	def test_other_company_templates_ignored(self):
		out = pick_rates([link("BEEF", "Kenya VAT Exempt - XX")], RATES)
		self.assertEqual(out, {"items": {}, "groups": {}})


if __name__ == "__main__":
	unittest.main()
