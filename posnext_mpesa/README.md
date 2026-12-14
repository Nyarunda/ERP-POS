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

The same patch also fixes a POSNext bug. The unit-of-measure dialog rounded weighed quantities to whole numbers, so 0.75 kg was charged as 1 kg.

Tested on ERPNext v15 with POSNext `version-15` (commit 4314b03, June 2026) in a real browser:
* a scale label added 0.75 kg;
* the M-Pesa dialog worked, including auto-select;
* a fake code was rejected;
* a split M-Pesa + cash sale went through, and receipts were marked as used.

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
4. **Scale labels**: install the `barcode_resolver` bridge app. In POSNext's item search, switch on **auto-add** so scanned labels go straight into the cart.
5. **Offline**: codes typed while offline are checked when POSNext syncs the sale. If a code is wrong, the sale appears in POSNext's failed/offline invoices list for a supervisor to fix.
