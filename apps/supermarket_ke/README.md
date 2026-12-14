# Supermarket KE

Kenyan supermarket extensions for the **built-in ERPNext Point of Sale** (ERPNext v15 and v16).

| Feature | What the cashier sees |
|---|---|
| **Weighing-scale barcodes** | Scan the label from the deli/produce scale and the item is added with the exact weight (e.g. 0.735 Kg). Price labels work too: the weight is worked out from the price. Scanning the same product again adds to the same line. |
| **M-Pesa till payments** | A **Confirm M-Pesa** button on the M-Pesa payment method. The cashier sees payments arriving on the till live, ticks the customer's one and the amount and receipt code are filled in. They can also send an **STK push** to the customer's phone. A sale can't be completed with an M-Pesa amount unless it matches real money received, and each M-Pesa receipt can only be used once. |
| **KRA VAT** | One command creates the 16 % / zero-rated / exempt item tax templates and a VAT-inclusive sales tax template. |
| **80 mm receipt** | A thermal receipt with KRA PIN, weighed quantities, M-Pesa reference, VAT analysis by rate and, when eTIMS is set up, the CU invoice number, signature and QR code. |
| **eTIMS-aware printing** | When Navari's `kenya_compliance` app is installed, the POS waits a few seconds for KRA to sign the invoice before printing, so the CU number and QR code are on the slip. |

KRA eTIMS itself is **not** re-implemented here. Use Navari's open-source app for it:
<https://github.com/navariltd/kenya-compliance> (OSCU) or their VSCU / Slade360 version from the Frappe Cloud Marketplace.

---

## 1. Install

```bash
cd ~/frappe-bench
bench get-app /path/to/supermarket_ke        # or your git URL
bench --site erp.yourshop.co.ke install-app supermarket_ke
bench --site erp.yourshop.co.ke migrate
bench build --app supermarket_ke
bench restart
```

Installing creates:
* the **Scale PLU** field on Item
* the **M-Pesa Till** field on POS Profile
* the **M-Pesa Receipts** field on Sales Invoice and POS Invoice
* two default scale label formats (prefix **21** = weight, **22** = price)
* the print formats **Supermarket Receipt** (Sales Invoice) and **Supermarket Receipt POS** (POS Invoice)
* the **Kg** unit of measure, set so quantities like 0.735 are allowed

## 2. Which invoice type to use (important for eTIMS)

* **ERPNext v16:** open **POS Settings** and set *Invoice Type* = **Sales Invoice**. Each till sale is then its own Sales Invoice, and `kenya_compliance` sends it to eTIMS straight away, so every customer gets a signed receipt.
* **ERPNext v15:** the POS creates *POS Invoices*. These only become a Sales Invoice when the cashier closes the shift, so eTIMS signs one combined invoice at closing, not each receipt. If customers need a signed eTIMS receipt at the till, move to v16 (recommended) or use the POS Awesome app, which writes Sales Invoices.

## 3. VAT setup (once per company)

```bash
bench --site erp.yourshop.co.ke execute supermarket_ke.setup.kenya_vat.setup \
  --kwargs "{'company': 'My Supermarket Ltd'}"
```

Then on each **Item** go to the **Taxes** table and pick the right template:

| Goods | Item Tax Template |
|---|---|
| Most goods | Kenya VAT 16% |
| Zero-rated goods (check the current VAT Act schedules) | Kenya VAT Zero Rated |
| Exempt goods such as unprocessed produce (check the current schedules) | Kenya VAT Exempt |

On the **POS Profile**, set *Taxes and Charges* to **Kenya VAT 16% Inclusive**, because shelf prices include VAT.
If you use `kenya_compliance`, also set the eTIMS *Taxation Type* (A–E) on each item, as its documentation describes.
Confirm the VAT treatment of your items with your tax adviser. Lists of exempt and zero-rated goods change with Finance Acts.

## 4. Weighing scales

1. Programme each product on the scale with a PLU (e.g. `123`) and set the label barcode format. Most CAS, DIGI, Aclas and Rongta scales print EAN-13 in one of these layouts:
   * `21 PPPPP WWWWW C`: prefix 21, 5-digit PLU, weight in grams, check digit
   * `22 PPPPP KKKKK C`: prefix 22, 5-digit PLU, price in shillings, check digit
2. In ERPNext open **Supermarket POS Settings** and change or add label formats to match your scale. The positions count from 1.
3. On each weighed **Item**:
   * *Default Unit of Measure* = **Kg**
   * **Scale PLU** = the PLU programmed on the scale (`123` and `00123` both work)
   * Give it a price per Kg in the POS Profile's price list.

How a barcode is matched:
* If the scanned code exactly matches an Item Barcode, that item is used as normal.
* Otherwise, if it matches a scale label format, it is read as a scale label. A wrong check digit is rejected, so a smudged label can't sell the wrong weight.
* For price labels, the quantity is rounded to 3 decimals. The line total can differ from the printed label by a few cents.

## 5. M-Pesa till

1. Get Daraja credentials at <https://developer.safaricom.co.ke> (sandbox first, then go-live for your till).
2. Create a **Mode of Payment** called e.g. *M-Pesa* and link it to an M-Pesa / bank account for your company.
3. Create an **Mpesa Till**:
   * *Transaction Type*: **CustomerBuyGoodsOnline** for a till, **CustomerPayBillOnline** for a paybill
   * *Business Short Code*: the store / head-office number for Buy Goods, the paybill number for Paybill
   * *Till Number*: the number customers pay to (Buy Goods)
   * Consumer key and secret. The passkey is only needed if you want STK push.
   * *Public Site URL*: e.g. `https://erp.yourshop.co.ke`. It must be HTTPS. Safaricom rejects URLs containing *mpesa, safaricom, exe, exec, cmd, sql, query*, so the form blocks them. The app's own callback paths avoid these words.
   * Mode of Payment: the one from step 2
4. Save, then click **Test Connection** and **Register C2B URLs**. Callback URLs carry a secret token. Don't share them.
5. On each **POS Profile**, set **M-Pesa Till** and add the M-Pesa mode of payment.
6. Select **Supermarket Receipt** (v16 / Sales Invoice) or **Supermarket Receipt POS** (v15 / POS Invoice) as the POS Profile print format. Allow pop-ups for the ERP site in the till's browser.

### At the till
* The customer pays to the till, or the cashier types the customer's number and clicks **Send prompt**.
* The payment appears in the dialog within seconds. If only one payment exactly matches the amount due, it is ticked automatically, and the cashier confirms the name with the customer.
* Click **Use selected**. You can combine several M-Pesa payments, or split the sale between M-Pesa and cash.
* If the customer sent too much, the excess shows as change.
* Cancelling the invoice releases its M-Pesa receipts so they can be used again.
* All payments are listed under **Mpesa Till Payment** (Unclaimed, Claimed or Ignored). An accountant can mark a stray payment *Ignored*, for example one that was refunded.

Settings on the till:
* *Require M-Pesa Receipt on POS Sales* (on by default): blocks submission unless the M-Pesa amount equals the selected receipts.
* *Show Payments From Last (minutes)*: how far back the dialog looks (default 120).

## 6. eTIMS receipt printing

When `kenya_compliance` is installed and **Supermarket POS Settings → Wait for eTIMS Before Printing** is ticked, the POS polls once a second, up to *Maximum Wait* (default 8 s), for the KRA signature before printing.
If KRA is slow, the receipt prints with "eTIMS signature pending" and the cashier can reprint from the past orders list.

## Using POSNext instead of the built-in POS

Tested with BrainWise POSNext (`version-15` branch) on ERPNext v15, in a real browser.

* **Pick one POS.** Installing POSNext replaces ERPNext's own *POS Settings* with its own, so the built-in POS screen can no longer read its settings.
* **Scale barcodes:** install the companion `barcode_resolver` app. It reads label formats from *Supermarket POS Settings*. Switch on auto-add in POSNext's item search.
* **M-Pesa:** apply the `posnext_mpesa` patch, which adds the M-Pesa dialog to POSNext's payment screen. Receipt codes travel on the payment row (*Sales Invoice Payment → M-Pesa Receipts*) and are checked by this app.
* **VAT:** tick **Tax Inclusive** in POSNext's POS Settings for each profile.
* **eTIMS:** POSNext creates Sales Invoices with *Update Stock* on, which is what `kenya_compliance` needs to sign each receipt. POSNext prints straight after submitting, so the CU number may only appear on a reprint.
* **Receipt:** set *Supermarket Receipt* as the POS Profile print format.

## Reconciliation, refunds and callback security

* **M-Pesa Till Reconciliation** (Script Report). Lists money received on a till in a time window, which sale used each payment and the cashier. It totals money not yet used and **M-Pesa on sales without a receipt**, which should be 0.
* **Mpesa Refund**. Returning a sale paid by M-Pesa, with an M-Pesa refund line, creates a *Pending* refund carrying the original receipt code and payer. An accountant sends the money back, then marks it *Refunded* with the method and reference. Cancelling the return cancels the refund.
* **Callback security** (on the Mpesa Till):
  * *Check Caller IP*: Off / Log only / Block, checked against an editable list of Safaricom ranges.
  * *Proxies in Front of ERPNext*: tells the app which `X-Forwarded-For` entry to trust, so a forged header can't get through.
  * **Regenerate Callback Token** button.
* **Simulate Payment (Sandbox)**. On a Sandbox till, this asks Safaricom's sandbox to send a real C2B notification to your callback URL.
* **Cashier permission**. On migrate, the *POSNext Cashier* role gets "select" (not read) access to Account. Without it, ERPNext v15.12x refuses to create a sale for a cashier.

## Tests

* `bench --site <site> execute supermarket_ke.tests.smoke.run`: end-to-end checks on demo data, rolled back afterwards. Run `supermarket_ke.demo.setup` first.
* `python -m pytest supermarket_ke/tests/test_scale_parser.py`: barcode parser tests, no bench needed.
* `node supermarket_ke/tests/js/test_builtin_pos.js`: tests the built-in POS script against stand-in ERPNext classes.

## Development notes

* POS customisation is in `public/js/pos_supermarket_ke.js`. It loads on the Point of Sale page through `page_js` and wraps methods on ERPNext's POS classes: `ItemSelector.set_search_value` / `filter_items`, `Controller.on_cart_update`, `Payment.render_payment_mode_dom` and `PastOrderSummary.print_receipt`. It was checked against ERPNext `version-15` and `version-16` branches as of December 2026. Recheck it after major ERPNext upgrades.
* Server pieces:
  * `scale.py` / `scale_parser.py`: barcodes
  * `till/`: Daraja client, callbacks, POS APIs, invoice checks
  * `receipt.py`: Jinja helpers
  * `etims.py`: eTIMS status
* Tests: `python -m pytest supermarket_ke/tests` runs the barcode parser tests without a bench.

License: MIT
