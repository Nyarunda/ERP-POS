---
name: posnext-patch
description: Use before changing anything on the POSNext till screen, the posnext_mpesa patch, its rebuild, or upgrading the pinned POSNext commit in ERP-POS.
---

# The POSNext patch

POSNext (BrainWise, AGPL-3.0) is cloned at build time and pinned to `POSNEXT_COMMIT` in `docker/Dockerfile`. All our
changes to it live in one file, `posnext_mpesa/supermarket-ke-posnext.patch`, applied in the image build and checked
by CI ("POSNext patch applies").

## What the patch changes today

| File | Change |
|---|---|
| `POS/src/components/sale/MpesaTillDialog.vue` (new) | M-Pesa dialog: list till payments, STK push, manual codes |
| `POS/src/components/sale/PaymentDialog.vue` | Tapping the till's M-Pesa method opens the dialog; codes on the payment row |
| `POS/src/composables/useInvoice.js` | Sends `mpesa_receipts` with each payment row |
| `POS/src/components/sale/ItemSelectionDialog.vue` | Weighed quantities keep decimals |
| `POS/src/composables/useSearchInput.js` | Scanner + auto-add on by default, remembered per till |
| `POS/src/utils/printInvoice.js` | Print with the POS Profile's format; wait for eTIMS |
| `POS/src/composables/useStock.js` | Stock status without rounding; `formatStockQty`, `stockText` |
| `POS/src/components/sale/ItemsSelector.vue` | Stock line under the price, unrounded badges, low levels from `supermarket_ke.stock` |
| `POS/index.html` | Removes BrainWise's demo banner links |
| `pos_next/api/pos_profile.py` | Missing `cint` import |
| `pos_next/api/items.py`, `POS/src/utils/stockValidator.js` | `get_item_detail` returns `is_stock_item`; stock check reads only `actual_qty` (non-stock items by barcode/label) |
| `POS/src/components/sale/InvoiceCart.vue` | A cart line is removed on blur at 0, not while a weight is typed |
| `POS/src/components/sale/PaymentDialog.vue` (more) | Stays open until the save ends; net subtotal with VAT-inclusive prices; overpayment rule |
| `POS/src/utils/cashTender.js` (new), `POS/src/composables/useQuickAmounts.js` | Kenyan-note cash quick amounts, overpayment rule (node tests: `posnext_mpesa/tests`) |
| `POS/src/pages/POSSale.vue` | Shift-open `_initializedKey` fix; stock refresh after a return; close the payment window on an empty result |
| `pos_closing_shift.py`, `POS/src/components/ShiftClosingDialog.vue` | Closing rows show the sale time |
| `POS/src/utils/printEod.js`, EOD print format | EOD report: QZ Tray when connected, else the browser print dialog; times to the minute |
| `ReturnInvoiceDialog.vue` | Decimal return quantities (weighed items), never rounded up to 1 |
| `POS/src/utils/itemTax.js` (new), `useInvoice.js` | Per-line VAT from `supermarket_ke.till.pos.item_tax_rates` (Item Tax Templates) |
| `POS/vite.config.js`, `POS/src/main.js` | Service worker `prompt` mode: a new version applies only with an empty cart |
| `pos_next/pos_next/print_format/pos_next_eod_report/...json` | EOD report reads `company_address` |

Keep it small: server logic goes in `supermarket_ke`, called from the patch with `call("supermarket_ke....")`, and
fails safe when `supermarket_ke` is absent.

## Changing it

1. Get POSNext at the pinned commit with the current patch applied (on the test bench `apps/pos_next`, or
   `git clone` + `git checkout <commit>` + `git apply`).
2. Edit; for a new file `git add -N <file>` so it shows in the diff.
3. Regenerate: `git diff -- POS/src POS/index.html POS/vite.config.js pos_next > posnext_mpesa/supermarket-ke-posnext.patch`
   (list every path the patch touches).
4. Check on a clean checkout of the pinned commit: `git apply --check posnext_mpesa/supermarket-ke-posnext.patch`.
5. Rebuild the screen: `cd apps/pos_next/POS && yarn build` (or `npm run build`), then
   `bench --site <site> clear-website-cache` (otherwise `/pos` serves old file names and shows a blank page), and
   `bench --site <site> migrate` if a print format or Python file changed.
6. Test in a browser as the demo cashier (`cashier@duka.test`), not only as Administrator.

## Upgrading POSNext

Change `POSNEXT_COMMIT` (and the branch in `docker/apps.json` if needed), make the patch apply again, rebuild, run
the smoke test and the POSNext user test scripts. CI's weekly "Latest POSNext version-15" step warns when upstream no
longer accepts the patch.

## POSNext facts worth knowing

- Installing it **replaces ERPNext's POS Settings** DocType with its own (per POS Profile); ERPNext's built-in POS
  screen stops working.
- Item stock badge: `ItemsSelector.vue`, shown only for `is_stock_item` items, `Math.floor`-ed; colours from
  `composables/useStock.js` `getStockStatus` (low threshold 10).
- Scale labels: POSNext calls an app named `barcode_resolver`
  (`barcode_resolver.barcode_resolver.doctype.barcode_rule.utils.resolve_barcode`).
- Offline sales queue lives in the browser (IndexedDB) of the till that made them.
- A new screen version is applied by `main.js` when the cart is empty (`registerType: "prompt"`); the patch
  includes `POS/vite.config.js`, so list it when regenerating.
- Silent printing needs QZ Tray and POSNext's *Setup QZ Certificate*; until then it logs a 417.
- `POS/` has no lockfile; install with `yarn install` like bench does.
