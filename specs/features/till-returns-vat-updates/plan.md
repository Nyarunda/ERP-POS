# Weighed returns, VAT per line, updates between sales: plan

| Area | Item | Change |
|---|---|---|
| POSNext patch | `ReturnInvoiceDialog.vue` | Quantity input `min 0.001`, `step any`, wider; `normalizeItemQuantity` clamps to (0, left] without forcing 1; plus/minus step 1 within limits (what 1) |
| Module | `supermarket_ke/till/tax_rates.py`, `till/pos.py` `item_tax_rates` | Item and item-group VAT rates from Item Tax Templates of the till's company (valid today; the till's tax category first); `require_profile_access` (2) |
| POSNext patch | `POS/src/utils/itemTax.js` (new), `useInvoice.js` | Loads the rates with the tax rules; each line's VAT uses `itemTaxRate`; without the method the single rate as before (2) |
| POSNext patch | `POS/vite.config.js`, `POS/src/main.js` | `registerType: "prompt"`, `skipWaiting: false`; `onNeedRefresh` applies the update when the cart is idle (3) |
| Tests | `test_till_tax_rates.py`, `posnext_mpesa/tests/item_tax.test.mjs`, smoke "0% VAT for exempt beef" | Template choice; per-line rate; live rates on the demo |
| Docs | `Till.md`, CHANGELOG, roadmap, `user-tests.json` | Cashier notes, deploy note |

Risks: the till makes one more request per shift (rates for all items; a few hundred rows). If the request fails the
till falls back to one rate, as before.
