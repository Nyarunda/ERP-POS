# Stock at the till: plan

## Design

Stock numbers already reach the till: POSNext loads `actual_qty` from ERPNext's `Bin` for the POS Profile's warehouse
and keeps it fresh (own sales and realtime). We change only how it is shown and judged:

- **Server (`supermarket_ke`)**: a new whitelisted method `supermarket_ke.stock.get_low_stock_levels(pos_profile)`
  returns `{"default": <Low Stock Level>, "levels": {item_code: warehouse_reorder_level}}` from ERPNext's standard
  *Item Reorder* rows for the profile's warehouse. Permission: `_require_pos_user()` and the profile must be one the
  user may use. Read-only, so GET is fine.
- **POSNext patch**: in `useStock.js`, `getStockStatus` stops rounding and returns a `text` label; a new
  `formatStockQty`. In `ItemsSelector.vue`, the grid card gets a stock line under the price, both badges show the
  unrounded quantity, and the low threshold comes from the levels loaded once from the server (cached per profile;
  falls back to 10 if `supermarket_ke` is absent).
- **Demo**: four new stock items (bar soap 24, toilet tissue 4 with reorder level 6, beef steak 0.735 kg with reorder
  level 0.5 and Scale PLU 46, candles 0), opening stock posted once with a Stock Reconciliation in the profile's
  warehouse. Existing demo items stay non-stock: POSNext refuses to sell a stock item with no stock, which would
  break the scale-label demo.

## Changes

| Area | Item | Change |
|---|---|---|
| DocType | Supermarket POS Settings | New field `low_stock_level` (Float, default 10); `modified` bumped |
| Module | `apps/supermarket_ke/supermarket_ke/stock.py` (new) | `get_low_stock_levels(pos_profile)` |
| POSNext patch | `POS/src/composables/useStock.js` | No rounding; `formatStockQty`; label text |
| POSNext patch | `POS/src/components/sale/ItemsSelector.vue` | Stock line on the card; unrounded badges; per-item low levels |
| Demo | `supermarket_ke/demo.py` | Stock items, opening stock, reorder levels |
| Smoke test | `smoke.py` section "Stock at the till" | Levels API (reorder level, default, permission); stock falls after a POS sale with stock update |
| Docs | `docs/SystemGuide/Till.md` | How to read the stock line; setting low levels |

## Slices (build and test after each)

1. Settings field + `stock.py` + smoke checks.
2. POSNext patch: formatting and colours; rebuild; browser check as the cashier.
3. Demo stock data; fresh-site check; screenshots.
4. Docs, CHANGELOG, user test scripts, workbook.

## Risks

- POSNext patch grows by two files; both are display-only. Upgrade risk is low; CI checks the patch applies.
- No money, VAT or eTIMS impact. Demo stock posts a Stock Reconciliation (stock value) on demo sites only.
