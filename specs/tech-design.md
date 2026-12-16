# Tech design: ERP-POS

Standard ERPNext and POSNext first; custom code only where they fall short.

## Parts

| Part | What | Why custom |
|---|---|---|
| ERPNext v15 | Accounts, stock, items, prices, customers, returns, pricing rules, loyalty, purchasing | — (standard) |
| POSNext (`pos_next`) | The till screen (Vue 3 SPA at `/pos`), shifts, offline queue, promotions | — (third-party, AGPL) |
| `supermarket_ke` | M-Pesa till (`till/`), scale labels (`scale.py`, `scale_parser.py`), Kenyan VAT setup, 80 mm receipt (`receipt.py` + print formats), eTIMS status (`etims.py`), reconciliation report, refunds, demo data, smoke test | Nothing standard covers Daraja C2B/STK with receipt checking, Kenyan scale labels or Kenyan receipts |
| `barcode_resolver` | Answers POSNext's `barcode_resolver` hook using `supermarket_ke`'s label rules | POSNext expects an app with this name |
| POSNext patch (`posnext_mpesa/`) | M-Pesa dialog, weighed-quantity fix, auto-add on, print format + eTIMS wait, EOD report and import fixes | POSNext has no M-Pesa receipt step and some bugs |
| Docker (`docker/`) | Image built from Frappe's layered build with pinned versions; local and production Compose files | Reproducible installs |

## Key decisions

| Decision | Why |
|---|---|
| POSNext rather than ERPNext's built-in POS | Offline mode, speed on cheap hardware, Sales Invoices per sale (eTIMS per receipt). Installing POSNext replaces ERPNext's *POS Settings*, so the built-in POS screen is retired |
| Patch POSNext at build time, pinned to a commit | Keeps our changes visible and small; CI fails loudly when upstream moves; no fork to maintain |
| M-Pesa receipts travel on the payment row (`Sales Invoice Payment.mpesa_receipts`) and are checked in `validate` / claimed in `on_submit` with a row lock | The server, not the till, decides whether money arrived; two tills cannot use one receipt |
| Callbacks are guest endpoints with a per-till token; optional caller-IP check counts back `proxy_hops` entries in `X-Forwarded-For` | Safaricom cannot authenticate; the first header entry can be forged |
| Refunds are records (`Mpesa Refund`) closed by an accountant, not automatic B2C | Reversal/B2C needs initiator credentials and approval; a record keeps the audit trail |
| eTIMS through Navari's `kenya_compliance`; we only wait for its signature before printing | KRA certification and device handling are theirs |
| Smoke test runs in the site, rolls back, ignores the shop's promotions | Same test on demo, CI and a live shop without changing data |
| `POSNext Cashier` gets *select* (not read) on Account | ERPNext v15.12x checks it when creating a sale for a cashier |

## Testing approach

- **Smoke test** (`supermarket_ke/tests/smoke.py`): every acceptance that can run on the server, in sections, with a
  printable HTML report; runs in CI against a fresh Docker build.
- **Unit tests**: pure logic (`scale_parser`) with pytest; built-in POS script with a Node harness.
- **Browser checks** of the till (POSNext) with Playwright as the demo cashier, by hand for each feature that changes
  the screen; written down as user test scripts.
- **CI**: unit tests, patch applies to the pinned commit (and an early warning for the newest POSNext), Docker build,
  smoke test, pages served, user-test workbook up to date.
