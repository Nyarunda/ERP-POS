# M-Pesa till payments for POSNext (Supermarket KE)

Adds a **M-Pesa** step to POSNext's payment screen. When the cashier taps the till's M-Pesa payment method, a dialog:

* lists payments received on the till in the last couple of hours, updating every few seconds;
* auto-ticks the payment if exactly one matches the amount due;
* can send an STK push prompt to the customer's phone (needs the passkey on the till);
* takes an M-Pesa code typed from the customer's SMS, for when the till is offline or a payment hasn't shown up yet.

The chosen receipt codes are saved on the M-Pesa payment row. The `supermarket_ke` app then checks on the server that:

* each code was really received on that till;
* the codes add up to the M-Pesa amount;
* no code is used twice.

The same patch also:
* fixes weighed quantities being rounded to whole numbers in the unit-of-measure dialog, which charged 0.75 kg as 1 kg;
* turns **scanner + auto-add on by default**, so scale labels go straight into the cart (each till remembers the cashier's choice);
* **prints with the POS Profile's print format** (e.g. *Supermarket Receipt*). POSNext otherwise used its own format right after a sale;
* **waits for KRA eTIMS** to sign the invoice before printing, up to the time set in *Supermarket POS Settings*. The CU number and QR code then appear on the slip. This works with silent (QZ Tray) printing too;
* removes BrainWise's demo-banner links, which failed to load on every page;
* fixes a missing import in POSNext's `get_receivable_accounts`, which crashed "Pay on Receivable Account".
* shows **remaining stock** on every stock item in the item list, with its unit and without rounding down
  (**0.735 Kg left**, not 0), coloured amber at the item's re-order level (or *Supermarket POS Settings* >
  **Low Stock Level**) and red when out;
* fixes POSNext's **End-of-Day (shift closing) report**. It asked for a POS Profile field `address` that doesn't exist (*"Unknown column 'address'"*), so it never printed. It now prints the street and town of the profile's *Company Address*.

Tested on ERPNext v15.129.0 with POSNext `version-15` (commit 4314b03, June 2026) in a real browser, as a cashier with only the POSNext Cashier role:
* a scale label added 0.75 kg;
* the M-Pesa dialog worked, including auto-select;
* a fake code was rejected;
* a split M-Pesa + cash sale went through, and receipts were marked as used;
* printing waited for the eTIMS signature and used the Supermarket Receipt format;
* an offline sale with a made-up code was refused by the server when it synced. It stays in that till's offline queue for a supervisor.

## Install

Requires `supermarket_ke` (installed and migrated) and `pos_next`.

```bash
./apply.sh ~/frappe-bench erp.yourshop.co.ke
```

The script applies the patch, rebuilds POSNext's screen and clears the page cache.
Run it again after every POSNext update. If the patch no longer applies, POSNext changed the same lines. Update the patch, or ask your developer to.

## Setup checklist

1. **Mpesa Till**: set it up and link it to each POS Profile, as described in the supermarket_ke README.
2. **POS Profile → Payments**: include the till's Mode of Payment (e.g. *M-Pesa*).
3. **POSNext POS Settings** for the profile: tick **Tax Inclusive**. POSNext ignores the inclusive flag on the tax template and would otherwise add 16% VAT on top of shelf prices.
4. **Scale labels**: install the `barcode_resolver` bridge app. Auto-add is on by default.
5. **Offline**: codes typed while offline are checked when POSNext syncs the sale. If a code is wrong, the sale appears in POSNext's failed/offline invoices list for a supervisor to fix.
