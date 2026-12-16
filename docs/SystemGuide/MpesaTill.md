# M-Pesa till

## How to use

**Accountant: set up a till.** In ERPNext search **Mpesa Till**, click **New**:
- Enter the till name, **Business Short Code**, **Till Number** and **Mode of Payment** (for example *M-Pesa*).
- Enter the Daraja consumer key and secret, and the passkey if you want STK push.
- Set **Public Site URL** to your HTTPS address and save.
- Click **Test Connection**, then **Register C2B URLs**. On a Sandbox till, **Simulate Payment (Sandbox)** sends a
  test payment from Safaricom.
- On each **POS Profile**, set **M-Pesa Till**.

**Cashier: take an M-Pesa payment.**
1. At checkout, tap **M-Pesa**. Payments received on your till in the last two hours are listed, newest first.
2. Ask the customer's name and tick their payment. If only one payment matches the amount, it is ticked already;
   still check the name.
3. Or type the customer's phone and click **Send prompt** (STK push); the payment appears when they enter their PIN.
4. Offline, or the payment isn't listed: type the code from the customer's SMS and the amount, then **Add**.
5. Click **Use selected**, then **Complete Payment**.

The sale is refused if the M-Pesa amount doesn't match the payments picked, if a code hasn't been received, or if it
was already used on another sale.

**Accountant: daily checks.**
- **M-Pesa Till Reconciliation** report: everything received, which sale used it, by which cashier. *M-Pesa on sales
  without a receipt* must be 0.
- **Mpesa Refund** list: returns paid back by M-Pesa wait here as *Pending*. Send the money (reversal or B2C), then set
  **Status** to *Refunded* with the method and reference.
- A payment that isn't a sale (for example a refunded one): open it in **Mpesa Till Payment** and set it *Ignored*.

**Callback security** (on the till): set **Check Caller IP** to *Log only* for a week, look at the Error Log, then
*Block*. **Proxies in Front of ERPNext**: 1 locally, 2 behind the production HTTPS proxy. **Regenerate Callback
Token** if the URL leaks (then **Register C2B URLs** again).

## Technical

- Code: `supermarket_ke/till/` (`daraja.py` client, `callbacks.py` guest endpoints, `pos.py` till endpoints,
  `invoice.py` sale rules and refunds); report `mpesa_till_reconciliation`.
- Records and rules: skill `pos-data-model`.
- Callback URL: `/api/method/supermarket_ke.till.callbacks.<c2b_validate|c2b_confirm|stk_result>?t=<token>`.
- Smoke test section "M-Pesa till", "Returns and refunds", "Reconciliation report", "Callback security".
