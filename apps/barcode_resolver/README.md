# barcode_resolver (Supermarket KE bridge for POSNext)

POSNext reads weighing-scale barcodes only when an app named `barcode_resolver` is installed.
This small app fills that slot. It reads the label formats you set in **Supermarket POS Settings** (from the `supermarket_ke` app), so the same scale setup works in POSNext.

```bash
bench get-app /path/to/barcode_resolver
bench --site yoursite install-app barcode_resolver
```

Requires `supermarket_ke` and `pos_next`. Set **Scale PLU** on weighed items as described in the supermarket_ke README.

POSNext can limit rules per POS Profile in its POS Settings → Barcode Rules table. There, enter the label **prefix** (e.g. `21`, `22`) as the rule name. Leave the table empty to use every enabled format.
