import unittest

from supermarket_ke.scale_parser import (
	ScaleBarcodeError,
	ean13_check_digit_ok,
	parse_scale_barcode,
	qty_from_price,
)

RULES = [
	{"enabled": 1, "prefix": "21", "value_type": "Weight", "total_length": 13, "plu_start": 3, "plu_length": 5,
	 "value_start": 8, "value_length": 5, "decimals": 3},
	{"enabled": 1, "prefix": "22", "value_type": "Price", "total_length": 13, "plu_start": 3, "plu_length": 5,
	 "value_start": 8, "value_length": 5, "decimals": 0},
]


def with_check(code12):
	total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(code12))
	return code12 + str((10 - total % 10) % 10)


class TestScaleParser(unittest.TestCase):
	def test_check_digit(self):
		self.assertTrue(ean13_check_digit_ok("4006381333931"))
		self.assertFalse(ean13_check_digit_ok("4006381333932"))

	def test_weight_label(self):
		code = with_check("210012300735")
		r = parse_scale_barcode(code, RULES)
		self.assertEqual(r["plu"], "00123")
		self.assertEqual(r["plu_stripped"], "123")
		self.assertAlmostEqual(r["value"], 0.735)
		self.assertEqual(r["value_type"], "Weight")

	def test_price_label(self):
		code = with_check("220004500450")
		r = parse_scale_barcode(code, RULES)
		self.assertEqual(r["plu_stripped"], "45")
		self.assertEqual(r["value"], 450)
		self.assertEqual(r["value_type"], "Price")
		self.assertEqual(qty_from_price(r["value"], 600), 0.75)

	def test_bad_check_digit_raises(self):
		code = with_check("210012300735")
		bad = code[:-1] + str((int(code[-1]) + 1) % 10)
		with self.assertRaises(ScaleBarcodeError):
			parse_scale_barcode(bad, RULES)
		self.assertIsNotNone(parse_scale_barcode(bad, RULES, validate_check_digit=False))

	def test_non_matching(self):
		self.assertIsNone(parse_scale_barcode("5901234123457", RULES))  # normal product EAN
		self.assertIsNone(parse_scale_barcode("21001230073", RULES))  # too short
		self.assertIsNone(parse_scale_barcode("ABC", RULES))

	def test_disabled_rule(self):
		rules = [dict(RULES[0], enabled=0)]
		self.assertIsNone(parse_scale_barcode(with_check("210012300735"), rules))

	def test_longest_prefix_wins(self):
		rules = RULES + [dict(RULES[0], prefix="220", plu_start=4, plu_length=4)]
		r = parse_scale_barcode(with_check("220123401000"), rules)
		self.assertEqual(r["prefix"], "220")
		self.assertEqual(r["plu"], "1234")

	def test_price_without_rate(self):
		with self.assertRaises(ScaleBarcodeError):
			qty_from_price(450, 0)


if __name__ == "__main__":
	unittest.main()
