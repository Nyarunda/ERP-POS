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
- **Mpesa Callback Log**, filter *Status = Failed*: should be empty. Every message from Safaricom is saved here first,
  then turned into a payment. One that fails (for example the database was busy) is retried every 5 minutes. After 10
  attempts you get an alert in the bell; fix the cause, open it and click **Retry Now**. Nothing in Failed means no
  payment is missing from the till.
- An M-Pesa prompt (STK) with no answer from Safaricom after 10 minutes shows **No Callback**, not Failed. The
  customer may still have paid: look for the payment on the till, or in the M-Pesa statement, before asking them to
  pay again.

**Cashiers and tills.** A cashier sees the M-Pesa payments, and sends prompts, only on the tills they are assigned to
(**POS Profile > Applicable for Users**). A till with nobody listed is open to every cashier, so list them.
Prompts are limited to 3 per phone number in 2 minutes and 15 per cashier in 10 minutes.

**Callback security** (on the till): set **Check Caller IP** to *Log only* for a week, look at the Error Log, then
*Block*. **Proxies in Front of ERPNext**: 1 locally, 2 behind the production HTTPS proxy. **Regenerate Callback
Token** if the URL leaks (then **Register C2B URLs** again).

## Technical

- Code: `supermarket_ke/till/` (`daraja.py` client, `callbacks.py` guest endpoints, `pos.py` till endpoints,
  `invoice.py` sale rules and refunds); report `mpesa_till_reconciliation`.
- Records and rules: skill `pos-data-model`.
- Callback URL: `/api/method/supermarket_ke.till.callbacks.<c2b_validate|c2b_confirm|stk_result>?t=<token>`.
- Callbacks (`callbacks.py`): `receive` stores the raw payload in **Mpesa Callback Log** and commits; `handle`
  processes it in a savepoint (`_process_c2b`, `_process_stk`); a failure keeps the log as Failed with the traceback.
  Safaricom is acknowledged once the callback is stored; if even storing fails, it gets a 500 so it sends again.
  `retry_pending` (every 5 minutes) retries Received/Failed logs up to 10 attempts, then alerts Accounts and System
  Managers. A successful STK callback is recorded as a payment even if its STK request is not saved yet. Amounts must
  be positive numbers.
- Till access (`pos.require_profile_access`): every till endpoint checks the POS Profile's users; System Managers may
  use any till. STK prompts are rate-limited in Redis (`STK_LIMITS`).
- Smoke test sections "M-Pesa till", "Returns and refunds", "Reconciliation report", "Callback security", "M-Pesa
  callbacks are never lost", "Till access".
