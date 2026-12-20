# Till end-to-end fixes: plan

## Design

All till-screen fixes are small edits in the POSNext patch; the two server fixes are in the patch (POSNext's own API
and closing data) and in `supermarket_ke` (branding signature after migrate). No new DocTypes, no money logic changed:
amounts, VAT and ledger postings are ERPNext's as before.

## Changes

| Area | Item | Change |
|---|---|---|
| POSNext patch | `pos_next/api/items.py` `get_item_detail` | Returns `is_stock_item`, so barcode and scale-label items carry it (what 1) |
| POSNext patch | `POS/src/utils/stockValidator.js` | Availability is `actual_qty` only; `stock_qty` (the requested qty) is no longer read as stock (what 1) |
| POSNext patch | `POS/src/components/sale/InvoiceCart.vue` | Typing 0 does not remove; leaving the box with 0 or empty removes (what 2) |
| POSNext patch | `POS/src/components/sale/PaymentDialog.vue` | Stays open while saving ("Processing..."), no double submit (3); notes-based quick amounts and overpayment rule (8); net subtotal when VAT-inclusive (9) |
| POSNext patch | `POS/src/composables/useQuickAmounts.js` | Cash suggestions: exact, next 100, 500, 1000 (8) |
| POSNext patch | `POS/src/pages/POSSale.vue` | `_initializedProfile` → `_initializedKey` (4); stock refresh after a return (5); dialog closed when the save returns nothing (3) |
| POSNext patch | `pos_closing_shift.py`, `ShiftClosingDialog.vue` | Transactions carry `posting_time`; the dialog shows it (6) |
| Module | `supermarket_ke/setup/branding.py`, `install.py` | After migrate: store *BrainWise Branding*'s signature (POSNext's `generate_signature`) with its defaults when it has none; a plain save is refused on a fresh site (7) |
| Docker | `docker/compose.prod.yaml` | `--innodb-buffer-pool-size=${DB_BUFFER_POOL_SIZE:-1G}` (10) |
| Unit tests | `supermarket_ke/tests/test_branding_signature.py` | Missing signature is created; an existing one is left alone |
| JS tests | `posnext_mpesa/tests/cash_tender.test.mjs` (node) | Quick amounts, overpayment rule |
| Smoke test | `supermarket_ke/tests/smoke.py` | Non-stock items by label and barcode report `is_stock_item` 0; branding signed |
| Docs | `docs/SystemGuide/PosNextTill.md`, CHANGELOG | Cashier notes; deploy notes |

## Slices

1. Non-stock barcode items and stock validator; the decimal-weight fix.
2. Payment window: saving state, quick amounts, overpayment, subtotal.
3. Shift-open error, return stock refresh, closing times.
4. Branding signature, database memory, docs, user tests.

## Risks

- Patch grows by about 200 lines in upstream files; each hunk is small and local. CI checks it applies.
- The payment window now waits for the server: if a save never answers, the cashier sees "Processing..." until
  POSNext's own request timeout ends it with an error (the dialog then closes as before).
- `innodb_buffer_pool_size` takes memory on the server; 1 GB fits the 8 GB VPS. Smaller servers set it in `.env`.
