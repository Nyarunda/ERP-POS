# Scale labels and weighed items

## How to use

**Set up an item sold by weight.**
- **Default Unit of Measure**: *Kg*.
- **Scale PLU**: the number programmed on the scale (for example *123*; leading zeros don't matter).
- A price per kg in the till's price list.

**Label formats.** In **Supermarket POS Settings**, the **Label Formats** table lists one row per label type:
- Defaults: prefix *21* = weight in grams, prefix *22* = price in shillings.
- Change the positions to match your scale's settings.

**At the till.** Scan the label. The item goes in with the weight, or with the weight worked out from the price.
- A damaged label (wrong check digit) is refused; reweigh or rescan.
- A normal product barcode that starts with 2 still works if it's saved on an item.

## Technical

- Parsing: `scale_parser.py` (pure, unit-tested); lookup and prices: `scale.py` (`resolve_scale_barcode`).
- POSNext: `apps/barcode_resolver` answers POSNext's `resolve_barcode` hook.
- POSNext's unit dialog used to round weights to whole numbers; fixed in the patch.
