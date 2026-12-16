# The till (POSNext)

## How to use

**Open a shift.** Sign in at `/pos`, choose your till (for example **Till 1**), click **Next**, enter the opening
cash and click **Open Shift**.

**Sell.**
- Scan a barcode or a scale label. Items go straight into the cart (auto-add is on; the scanner icon turns it off).
- Type in the search box to find an item by name.
- Each stock item shows how much is left in your till's store.

**Take payment.** Click **Checkout**, then:
- **Cash**: tap **Cash** and enter the amount given; the change shows.
- **M-Pesa**: tap **M-Pesa**. See [MpesaTill.md](MpesaTill.md).
- **Split**: pay part by M-Pesa and the rest by cash.

Click **Complete Payment**. The receipt prints when KRA eTIMS has signed the sale (a few seconds).

**Offline.** If the internet drops, keep selling. Sales are kept on this till and sent when the internet is back.
If the server refuses one (for example a wrong M-Pesa code), it stays in the offline list (the number on the Wi-Fi
icon) for a supervisor to fix.

**End of day.** Close the shift, count the cash, and print the **End-of-Day report**.

## Technical

- POSNext `version-15` at the pinned commit with our patch (`posnext_mpesa/`); see skill `posnext-patch`.
- Sales are Sales Invoices (`update_invoice` / `submit_invoice` in `pos_next.api.invoices`).
- Cashier role: POSNext Cashier, plus *select* on Account (set on migrate).
- Print: POS Profile print format (*Supermarket Receipt*), after `supermarket_ke.etims.etims_status` says signed
  or the wait in *Supermarket POS Settings* runs out.
- POSNext's *POS Settings* (per profile): tick **Tax Inclusive**.
