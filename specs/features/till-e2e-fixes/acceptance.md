# Till end-to-end fixes: acceptance

| # | Given | When | Then | Checked by |
|---|---|---|---|---|
| 1 | Tomatoes (non-stock, Kg, PLU 123) | Scan label 2100123012503 (1.25 kg) | Line with 1.25 Kg, no stock error | smoke "non-stock weighed item", user test 1 |
| 2 | Soda (non-stock) in the cart | Tap plus | Quantity 2 | smoke "non-stock item scanned by barcode", user test 1 |
| 3 | Beef in the cart at 1 | Type 0.85 in the quantity | Line stays at 0.85 Kg | user test 2 |
| 4 | A line in the cart | Clear the box and leave it | Line removed | user test 2 |
| 5 | A sale at checkout | Complete Payment | Window shows "Processing..." until the cart clears; Checkout not reachable | user test 3 |
| 6 | No shift | Open a shift | No script error; "You can now start making sales" | user test 3 |
| 7 | A sold item | Return it | Item list shows the higher stock | user test 4 |
| 8 | Sales in the shift | Close Shift | Each row shows the sale's time | user test 4 |
| 9 | KES 240 due, cash | Open payment | Quick amounts 240, 300, 500, 1000; paying 500 asks nothing | `cash_tender.test.mjs`, user test 3 |
| 10 | KES 240 due | Pay 2000 cash | "Large Overpayment" asked | `cash_tender.test.mjs` |
| 11 | VAT-inclusive till | Open payment | Subtotal and Tax match the cart | user test 3 |
| 12 | Branding without signature | Migrate | Signature set, no hourly error | `test_branding_signature.py` |
| 13 | Production compose | `docker compose config` | db command has the buffer pool setting | CI syntax checks (compose config) |
