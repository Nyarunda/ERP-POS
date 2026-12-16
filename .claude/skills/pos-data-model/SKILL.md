---
name: pos-data-model
description: Use before touching sales, payments, M-Pesa, refunds, stock, items, prices, VAT, eTIMS or the ERPNext ledger in ERP-POS.
---

# ERP-POS data model

Standard ERPNext v15 holds the books and the stock. Our records sit beside it; none of them posts to the ledger.

## Sales

- Every till sale is a **Sales Invoice** created by POSNext (`pos_next.api.invoices.update_invoice` →
  `submit_invoice`), with `is_pos=1`, `update_stock=1`, `pos_profile` set. Consolidated invoices (`is_consolidated`)
  are ignored by our checks.
- Payments are rows in `Sales Invoice Payment` (one per Mode of Payment). The M-Pesa row carries
  `mpesa_receipts` (custom field, comma list). The parent field `Sales Invoice.mpesa_receipts` is filled from the rows
  in `validate` for printing.
- Returns are return invoices (`is_return=1`, `return_against`), negative payment rows.
- Never post GL entries by hand; never edit a submitted invoice. Correct by cancel or return.

## M-Pesa (`supermarket_ke/till/`)

| Record | Holds | Written by |
|---|---|---|
| `Mpesa Till` | Daraja settings per till: short code, till number, Mode of Payment, consumer key/secret, passkey (password fields), callback token, IP check, `proxy_hops`, enforcement | Accountant |
| `Mpesa Till Payment` | One per M-Pesa receipt (name = receipt code): amount, time, payer, phone, status Unclaimed / Claimed / Ignored, `against_invoice`, `claimed_by` | `callbacks.record_payment` only (C2B confirm, STK result, demo) |
| `Mpesa STK Request` | One per STK push: status Pending / Success / Failed / Cancelled | `pos.send_stk_push`, `callbacks.stk_result` |
| `Mpesa Refund` | One per M-Pesa refund owed after a return: Pending → Refunded / Cancelled | `invoice._create_refund`; closed by an accountant |
| `POS Profile.mpesa_till` | Which till a profile uses | Setup |

Rules (`till/invoice.py`): on `validate`, every code must exist, belong to the profile's till, not be Ignored or
claimed by another invoice; on submit the codes must total the M-Pesa amount (when the till enforces). On
`on_submit`, codes are claimed under a row lock (`select ... for update`). On cancel they are released. A return with
an M-Pesa refund creates a Pending `Mpesa Refund`.

## Stock and items

- Stock levels are ERPNext's (`Bin.actual_qty` per warehouse; the POS Profile's warehouse). Never store a copy.
- Weighed items: stock UOM `Kg` (not whole-number), `Item.scale_plu` (custom field) matches the scale's PLU.
- Scale label formats: `Supermarket POS Settings.scale_rules` (`Scale Barcode Rule`): prefix, positions, Weight or
  Price, decimals. Parsing is pure (`scale_parser.py`); item and price lookup in `scale.py`.
- Prices: `Item Price` in the profile's selling price list; promotions are ERPNext Pricing Rules / POSNext offers.

## Tax and receipts

- VAT: `setup/kenya_vat.py` creates Item Tax Templates (16 %, Zero Rated, Exempt) and a VAT-inclusive Sales Taxes
  template. POSNext needs **Tax Inclusive** ticked in its own POS Settings per profile.
- Receipt: print formats *Supermarket Receipt* (Sales Invoice) and *Supermarket Receipt POS* (POS Invoice), Jinja
  helpers `vat_summary`, `format_qty` (`receipt.py`).
- eTIMS: Navari's `kenya_compliance` adds `custom_successfully_submitted` etc. to Sales Invoice and signs in the
  background; `etims.etims_status` tells the till when to print.

## Permissions

- Cashiers: POSNext Cashier role. Our till endpoints check `_require_pos_user()` (create on Sales Invoice or POS
  Invoice). `install._cashier_can_select_accounts` gives the role *select* on Account (ERPNext needs it).
- Callbacks are guest endpoints checked by the till's token (`?t=`), optionally by caller IP.
