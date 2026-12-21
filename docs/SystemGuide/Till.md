# The till (POSNext)

## How to use

**Open a shift.** Sign in at `/pos`, choose your till (for example **Till 1**), click **Next**, enter the opening
cash and click **Open Shift**.

**Sell.**
- Scan a barcode or a scale label. Items go straight into the cart (auto-add is on; the scanner icon turns it off).
- Type in the search box to find an item by name.
- Each stock item shows how much is left in your till's store, under the price (also in the corner badge, and in
  the **Qty** column in list view):
  - green, for example **24 Nos left** or **0.735 Kg left**: in stock;
  - amber, **4 Nos left · Low**: at or below the item's low level, time to restock;
  - red, **Out of stock**.
  The number goes down as you add items to the cart and after each sale, on every till.

**Set the low level.** By default an item is *Low* at 10 or fewer. For one item: open the **Item**, section
**Auto Re-order**, add a row with your till's warehouse and a **Re-order Level** (for example 6). For all items without
their own level: *Supermarket POS Settings* > **Low Stock Level**. The till picks up changes when it is next opened or
reloaded.

**Weighed goods without a label.** Tap the item, then type the weight in the cart line (for example 0.85 for 850 g).
The line stays while you type; it is removed only if you leave the box empty or at 0.

**Take payment.** Click **Checkout**, then:
- **Cash**: tap **Cash** and enter the amount given, or tap a quick amount (the exact amount, then the next 100, 500
  and 1000 notes); the change shows. The till asks to confirm only when the cash is far above the bill (more than
  twice the total and the next 1000), which is usually a double tap or an extra zero.
- **M-Pesa**: tap **M-Pesa**. See [MpesaTill.md](MpesaTill.md).
- **Split**: pay part by M-Pesa and the rest by cash.

Click **Complete Payment**. The button shows **Processing...** while the sale saves; wait for the cart to clear
before starting the next customer. The receipt prints when KRA eTIMS has signed the sale (a few seconds).

**Returns.** **Return Invoice**, pick the sale, tick the items, give a reason, **Create Return**. The returned stock
shows on the item list straight away. Weighed items can be returned in part: type the kilos (for example 0.4 of 0.9).

**VAT on screen.** Each line shows its own VAT: exempt goods (meat, vegetables) none, standard goods 16%, from the
item's tax template, the same as the receipt.

**Updates.** After the manager updates the system, each till switches to the new version by itself the next time its
cart is empty (the page reloads once, a few seconds after a sale).

**Offline.** If the internet drops, keep selling. Sales are kept on this till and sent when the internet is back.
If the server refuses one (for example a wrong M-Pesa code), it stays in the offline list (the number on the Wi-Fi
icon) for a supervisor to fix.

**End of day.** Close the shift: the list shows each sale with its time. Count the cash and enter it (enter 0 for a
method with no sales, then leave the box), click **Close Shift**, and print the **End-of-Day report** (tap **Print EOD Report** if it did not open by itself; it
opens in the browser's print dialog unless QZ Tray silent printing is set up). To reprint later: desk >
**POS Closing Shift** > open the shift > **Print**, format *POS Next EOD Report*.

## Technical

- POSNext `version-15` at the pinned commit with our patch (`posnext_mpesa/`); see skill `posnext-patch`.
- Sales are Sales Invoices (`update_invoice` / `submit_invoice` in `pos_next.api.invoices`).
- Cashier role: POSNext Cashier, plus *select* on Account (set on migrate).
- Print: POS Profile print format (*Supermarket Receipt*), after `supermarket_ke.etims.etims_status` says signed
  or the wait in *Supermarket POS Settings* runs out.
- POSNext's *POS Settings* (per profile): tick **Tax Inclusive**.
- Stock on the item list: POSNext loads `actual_qty` from `Bin` for the profile's warehouse and refreshes it after
  sales (own till, and realtime from others). Our patch (`useStock.js`, `ItemsSelector.vue`) shows it unrounded with
  the stock UOM and colours it by `supermarket_ke.stock.get_low_stock_levels(pos_profile)`: each item's
  `Item Reorder.warehouse_reorder_level` for the warehouse, else *Supermarket POS Settings* `low_stock_level`
  (unset = 10). The levels are cached in the browser per profile (`ske_low_stock_<profile>`) for offline use.
- Patch fixes from the 20 Dec end-to-end test (`specs/features/till-e2e-fixes/`): `get_item_detail` returns
  `is_stock_item` and the stock check reads only `actual_qty` (non-stock items by barcode or label were capped at 1);
  the cart removes a line only on blur; the payment window stays open until the save ends (`completing` guard);
  `_initializedKey` fix after opening a shift; stock refresh after a return; closing rows carry `posting_time`;
  cash quick amounts and the overpayment rule in `POS/src/utils/cashTender.js` (node tests in `posnext_mpesa/tests`).
- After migrate, `supermarket_ke.setup.branding.ensure_branding_signature` signs *BrainWise Branding* once if it has
  no signature (POSNext otherwise logs "Missing Signature" every hour). It stores the signature from POSNext's `generate_signature()` with the default values, because a plain save is refused on a site where the settings were never stored.
- EOD report (`POS/src/utils/printEod.js`): QZ Tray when connected, else `/printview?...&trigger_print=1` in a new
  window, opened before any `await` so the click's user gesture is not lost; times formatted with
  `frappe.utils.format_datetime(..., "yyyy-MM-dd HH:mm")` in the print format.
- 21 Dec (`specs/features/till-returns-vat-updates/`): return quantities take decimals (`ReturnInvoiceDialog.vue`
  `normalizeItemQuantity`, `minReturnQty`); per-line VAT from `supermarket_ke.till.pos.item_tax_rates` via
  `POS/src/utils/itemTax.js` in `useInvoice.recalculateItem` (single rate when the method is absent); service worker
  `registerType: "prompt"`, `skipWaiting: false`, applied from `main.js` when the cart store is empty and not submitting.
