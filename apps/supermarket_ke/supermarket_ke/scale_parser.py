"""Pure-Python parsing of weighing-scale (variable measure) barcodes.

No Frappe imports here so it can be unit-tested anywhere.

A rule describes one label layout, e.g. the common EAN-13 layout
	2 1 C C C C C W W W W W K
	prefix=21, PLU at 3-7, value at 8-12, K = check digit
"""

from __future__ import annotations


def ean13_check_digit_ok(code: str) -> bool:
	if len(code) != 13 or not code.isdigit():
		return False
	digits = [int(c) for c in code]
	total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits[:12]))
	return (10 - total % 10) % 10 == digits[12]


def _get(rule, key, default=None):
	if isinstance(rule, dict):
		value = rule.get(key, default)
	else:
		value = getattr(rule, key, default)
	return default if value is None else value


class ScaleBarcodeError(ValueError):
	pass


def parse_scale_barcode(code: str, rules, validate_check_digit: bool = True):
	"""Return a dict describing the label, or None if no rule matches.

	Raises ScaleBarcodeError when a rule matches but the barcode is damaged
	(bad check digit), so the cashier rescans instead of selling the wrong weight.
	"""
	code = (code or "").strip()
	if not code.isdigit():
		return None

	active = [r for r in rules if int(_get(r, "enabled", 1) or 0)]
	# longest prefix first so "220" wins over "22"
	active.sort(key=lambda r: len(str(_get(r, "prefix", ""))), reverse=True)

	for rule in active:
		prefix = str(_get(rule, "prefix", "")).strip()
		total_length = int(_get(rule, "total_length", 13) or 13)
		if not prefix or len(code) != total_length or not code.startswith(prefix):
			continue

		if validate_check_digit and total_length == 13 and not ean13_check_digit_ok(code):
			raise ScaleBarcodeError("Check digit is wrong - please rescan the label")

		plu_start = int(_get(rule, "plu_start", 3)) - 1
		plu_len = int(_get(rule, "plu_length", 5))
		val_start = int(_get(rule, "value_start", 8)) - 1
		val_len = int(_get(rule, "value_length", 5))
		decimals = int(_get(rule, "decimals", 3) or 0)

		plu = code[plu_start : plu_start + plu_len]
		raw_value = code[val_start : val_start + val_len]
		if len(plu) != plu_len or len(raw_value) != val_len:
			continue

		value = int(raw_value) / (10**decimals)
		return {
			"prefix": prefix,
			"plu": plu,
			"plu_stripped": plu.lstrip("0") or "0",
			"value": value,
			"value_type": _get(rule, "value_type", "Weight"),
		}
	return None


def qty_from_price(label_price: float, unit_rate: float, precision: int = 3) -> float:
	if not unit_rate or unit_rate <= 0:
		raise ScaleBarcodeError("Item has no selling price, cannot work out the weight from a price label")
	return round(label_price / unit_rate, precision)
