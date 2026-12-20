# Till end-to-end fixes: requirements

*Branch `fix/till-end-to-end`. Found by a full day on the duka-demo till (20 Dec 2026): open shift, sell by search,
barcode and scale label, cash, return, close shift.*

## Why

The till works for simple sales, but a real supermarket day hits several faults: weighed and non-stock goods are
refused, a decimal weight deletes the line, the old cart stays on screen with **Checkout** live while a sale saves (a
double-charge risk), the item stock is wrong after a return, and small faults confuse cashiers (times, totals, change
warnings) or fill the Error Log.

## What

1. A non-stock item (for example loose tomatoes or soda) scanned by barcode or scale label goes in at its quantity or
   weight. Today anything above 1 is refused as "out of stock".
2. Typing a weight such as 0.85 into a cart line keeps the line. A line is removed only when the cashier leaves the
   box with 0 or nothing in it, or taps minus at 1.
3. After **Complete Payment** the payment window stays open with the button showing "Processing..." and disabled, until
   the sale is saved (then the cart clears) or fails (then the error shows). The old cart and **Checkout** are never
   usable while a sale saves.
4. Opening a shift finishes its setup without a script error: the "ready to sell" message shows and the screen lock
   (when enabled in POS Settings) starts.
5. After a return, the item list shows the returned stock (for example Candles 29 → 30) without a manual refresh.
6. The Close Shift window shows each sale's real time, not 3:00 AM.
7. The hourly "BrainWise Branding - Missing Signature" entry stops appearing in the Error Log.
8. Cash quick amounts match Kenyan notes: the exact amount, then the next 100, 500 and 1000 (KES 240 → 240, 300,
   500, 1000). Paying with the next note up gives no "Large Overpayment" question; it is asked only when the cash is
   above both twice the total and the next round 1000.
9. With VAT-inclusive prices, the payment window shows the same Subtotal (before VAT), Tax and Grand Total as the cart.
10. Production databases get a memory setting sized for a shop server (default 1 GB, changeable in `docker/.env`).

## Out of scope

- Asking for a weight when a weighed item is tapped (it goes in as 1 kg; the cashier types the weight, which now works).
- The return window's layout jump, Close Shift speed for very large shifts, and the demo's ERPNext item groups.
- Why the demo server answers slowly (5–6 s per sale): needs a look on the server (see the deploy notes).

## Open questions

- None. Defaults: database memory 1 GB; overpayment rule as in 8.
