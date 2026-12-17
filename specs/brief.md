# Brief: ERP-POS

## The problem

Kenyan supermarkets and minimarts need a till that is fast at the counter and keeps the books right behind it.
Most local POS products are either simple sales recorders with a thin back office, or expensive closed systems.
Typical pain:

- **M-Pesa leaks money.** Cashiers type an M-Pesa amount and nobody checks that the money arrived. Fake or reused
  confirmation messages go unnoticed until the bank statement.
- **Weighed goods** (produce, meat, deli) need scale labels read at the till, with the exact weight or price.
- **KRA compliance**: VAT-inclusive shelf prices with mixed rates (16 %, zero-rated, exempt), and every receipt
  signed through eTIMS.
- **Stock**: cashiers and managers cannot see what is left, so shelves run empty or customers are promised goods
  that are not there.
- **Internet drops**: the till must keep selling offline.

## Who uses it

| User | Needs |
|---|---|
| **Cashier** (POSNext Cashier role) | Fast scanning, scale labels, take cash / M-Pesa / split payments, see stock, print a valid receipt, work offline. Cannot see the books |
| **Supervisor / shift manager** | Open and close shifts, approve returns and refunds, fix offline sales, check cash and M-Pesa at shift end |
| **Accountant** | M-Pesa reconciliation, refunds, VAT, eTIMS, ledgers in ERPNext |
| **Owner** | Sales, margins and stock across tills and branches, from anywhere |
| **Implementer** (us) | Install for a new shop in a day; upgrade safely |
| **Platform admin** (us, running ERP-POS as a service) | Onboard a shop in one form and have its own site at `<shop>.<our domain>` ready in minutes; plans by number of tills; suspend and resume; later billing, backups and health for every shop from one Control Center |

## What the product must do

1. Sell from POSNext with barcode and scale-label scanning, offline, with cash, M-Pesa and split payments.
2. Prove every M-Pesa shilling: payments arrive from Safaricom (C2B or STK push), the cashier picks them, the server
   checks amount and single use, and a reconciliation report shows anything unbacked.
3. Handle returns and M-Pesa refunds with an audit trail.
4. Price with VAT included; print an 80 mm receipt with KRA PIN, VAT analysis and eTIMS details.
5. Keep stock in ERPNext and show it where decisions are made, including at the till.
6. Run on Docker locally and in production with HTTPS, backups and pinned, tested versions.

## Constraints

- Kenya: KES, M-Pesa (Daraja), KRA VAT and eTIMS (through Navari's `kenya_compliance`), Africa/Nairobi time.
- Standard ERPNext v15 for accounting and stock; POSNext (AGPL-3.0, BrainWise) for the till, changed only through
  our small patch.
- Supermarket hardware: barcode scanners, label scales (EAN-13 weight/price labels), 80 mm thermal printers, cash
  drawers.
- Cheap to run: one small server per shop or group of shops; local monthly POS subscriptions sell for roughly
  KES 2,000 to 6,000 per month.
