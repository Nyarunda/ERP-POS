# Weighed returns, VAT per line, updates between sales: acceptance

| # | Given | When | Then | Checked by |
|---|---|---|---|---|
| 1 | A paid sale of 0.9 kg beef (KES 675) | Return Invoice, tick the beef | Return quantity 0.9 of 0.9, refund KES 675 | user test 1 |
| 2 | Same | Type 0.4 | 0.4 kept, refund KES 300; plus goes to 0.9, not 1.4 | user test 1 |
| 3 | Exempt beef and standard-rate soap | Add both to the cart | Beef line no VAT; soap 24.83 VAT on 180; payment window Subtotal + Tax = Total | user test 2, `item_tax.test.mjs`, smoke |
| 4 | Item Tax rows with dates and categories | Rates are picked | Valid today, the till's category first, latest date | `test_till_tax_rates.py` |
| 5 | A till with items in the cart and a new version on the server | The new version downloads | No reload until the cart is empty; then it reloads | user test 3 |
