# Receipts, VAT and KRA eTIMS

## How to use

**VAT setup (once per company).** Run
`bench --site <site> execute supermarket_ke.setup.kenya_vat.setup --kwargs "{'company': '<Company>'}"`. Then:
- On each item, in the **Taxes** table, pick *Kenya VAT 16%*, *Zero Rated* or *Exempt*.
- On the POS Profile, set **Taxes and Charges** to *Kenya VAT 16% Inclusive*.
- In POSNext's **POS Settings** for the profile, tick **Tax Inclusive**.

Check your items' VAT treatment with your accountant; the lists change with Finance Acts.

**Receipt.** Set **Print Format** on the POS Profile to *Supermarket Receipt*. It shows:
- your KRA PIN, the items with weights, payments and M-Pesa codes;
- VAT by rate;
- the KRA eTIMS invoice details and QR code once signed.

**eTIMS.** Install Navari's `kenya_compliance` app and set up your eTIMS device as its guide says. In **Supermarket POS
Settings**, **Wait for eTIMS Before Printing** holds the print for up to the set seconds. If KRA is slow, the receipt
says "eTIMS signature pending"; reprint it later.

## Technical

- `setup/kenya_vat.py`, `receipt.py` (`vat_summary`, `format_qty`), print formats in `supermarket_ke/print_format/`,
  `etims.py` (`etims_status`).
- The POSNext patch makes printing use the POS Profile's format and wait for eTIMS.
