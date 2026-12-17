# M-Pesa go-live fixes: requirements

*Branch `fix/go-live-payments`. Fixes from an outside code review (17 Dec 2026), checked against the code before going
live with a client. A fix: requirements only.*

## Confirmed in the code

1. `c2b_confirm` and `stk_result` acknowledged "Success" even when saving the payment failed; the payment was only in
   the Error Log.
2. A successful STK callback arriving before its `Mpesa STK Request` was saved was dropped ("Ignored").
3. An STK request with no callback after 10 minutes was marked Failed, though the customer may have paid.
4. Till endpoints took any `pos_profile`: a cashier could read another till's unclaimed payments and send prompts
   from it.
5. Nothing limited STK prompts.

## What

1. Every callback is stored as received (**Mpesa Callback Log**) and committed before processing; processing runs in
   a savepoint; a failure keeps the log as Failed with the error. Acknowledge once stored; if storing fails, answer
   500 so Safaricom retries. Retry Received/Failed logs every 5 minutes, up to 10 attempts, then alert Accounts and
   System Managers; **Retry Now** on the log.
2. A successful STK callback records the payment even without its request; one without payment is kept as Ignored.
3. Unanswered requests become **No Callback**, with a note to check before asking the customer to pay again.
4. Amounts that are not positive numbers fail processing (kept for review), never saved as 0.
5. Till endpoints (`get_pos_bootstrap`, `get_unclaimed_payments`, `send_stk_push`, `get_stk_status`,
   `get_low_stock_levels`) require the user to be on the profile's users, or the profile to list nobody, or System
   Manager.
6. STK prompts: at most 3 per phone in 2 minutes and 15 per cashier in 10 minutes.

## Out of scope (next, from the same review)

Refund approvals (maker-checker), eTIMS Confirmed / Pending / Failed on receipts, realtime instead of polling for the
payment list, indexes and a load test, Daraja STK query and transaction-status reconciliation, SaaS: provisioning
without the root password in workers, off-server backups per shop.

## Checked by

Smoke test sections "M-Pesa callbacks are never lost" (7 checks) and "Till access" (4 checks); an HTTP test of
`c2b_confirm` with a broken payload, then the retry job; user test scripts below.
