# Roadmap

*Ordered list of features. Status: **Next** → **In progress** → **Done** (with PR). A feature is Done only when its
acceptance passes (tests and the user test scripts on the test site) and the docs are updated. Replan here, not in
the chat.*

## Done (on `main`)

Built before the spec loop, in direct commits; user test scripts for what still needs a hand check are in
`specs/features/<slug>/user-tests.json`.

| # | Feature | Spec | Commit | Left to check by hand |
|---|---|---|---|---|
| 1 | **M-Pesa till**: C2B and STK push callbacks, receipt checking on sales, single use, split payments | `specs/features/mpesa-till/` | e14efa6 | A real sandbox payment with **Simulate Payment (Sandbox)**; then production keys and **Register C2B URLs** |
| 2 | **Scale labels**: weight and price EAN-13 labels, Scale PLU, damaged labels rejected; POSNext bridge (`barcode_resolver`) | `specs/features/scale-labels/` | e14efa6 | Labels printed by the shop's own scales |
| 3 | **VAT and receipts**: Kenyan VAT templates, VAT-inclusive prices, 80 mm Supermarket Receipt | `specs/features/receipts-vat/` | e14efa6 | Print on the shop's thermal printer |
| 4 | **POSNext integration**: M-Pesa dialog, weighed-quantity fix, auto-add, print format, eTIMS wait, cashier permission, EOD report fix | `specs/features/posnext-till/` | 2b7b7a7, 6ba1863 | eTIMS on a real KRA device with `kenya_compliance`; supervisor fixing a refused offline sale |
| 5 | **Reconciliation, refunds and callback security** | `specs/features/mpesa-till/` | 2b7b7a7 | A week on *Log only* before switching the IP check to *Block* |
| 6 | **Docker, production setup, CI, smoke test with report** | (before the spec loop) | 2b7b7a7, b0f7fae | Production deploy on a real server with HTTPS |
| 7 | **Working rules**: `AGENTS.md`, specs, skills, system guide, CHANGELOG, user-test workbook | — | PR #1 | — |
| 8 | **Stock at the till**: remaining stock with units on POSNext's item list, low levels from re-order levels | `specs/features/pos-stock-visibility/` | PR #2 | Live update across two tills; changing low levels (user tests 2 and 3) |
| 9 | **SaaS Control Center**: onboard shops, a site per shop at `<shop>.<domain>`, plans with till limits, suspend/resume, HTTPS per shop | `specs/features/saas-control-center/` | PR #3 | Platform domain not chosen yet; HTTPS on a real server with the wildcard DNS record (user test 4) |
| — | **Ready-made image**: CI publishes `ghcr.io/nyarunda/erp-pos` after every check; layers reordered | `specs/features/prebuilt-image/` | PR #4 | Pull on the owner's PC |
| — | **M-Pesa go-live fixes** (callbacks never lost, STK race, No Callback, till access, prompt limits) from the 17 Dec review | `specs/features/go-live-payments/` | PR #5 | A real KES 1 payment on the client's till (user test 1) |
| — | **A new server in one command**: `docker/server/install.sh`, `secure-server.sh`, `erp-pos` | `specs/features/server-install/` | PR #6, PR #7 (asks again on an empty answer) | — (first run on the Contabo VPS done 20 Dec: admin.posawesome.com) |
| — | **Till fixes from the 20 Dec end-to-end test**: non-stock items by barcode/label, decimal weights, payment window while saving, return stock, closing times, Kenyan cash amounts, branding log noise, DB cache | `specs/features/till-e2e-fixes/` | PR #8 | User tests 1–4 on duka-demo after deploy; server speed check on the VPS |
| — | **End-of-Day report prints without QZ Tray** (browser print dialog), times to the minute | `specs/features/eod-print-without-qz/` | PR #9 | User test 1 on a till without QZ Tray |
| — | **`erp-pos update` works as root** (git runs as the folder's owner; repairs root-owned `.git` files) | `specs/features/erp-pos-git-owner/` | PR #10, PR #12 | `erp-pos update` as root on the VPS |
| — | **Weighed returns, VAT per line on the till, updates only with an empty cart** | `specs/features/till-returns-vat-updates/` | PR #11 | User tests 1–3 on duka-demo |

## In progress

Nothing.

## Next (in order): what makes us competitive

Kenyan competitors (SimbaPOS, Uzapoint, Veira, Zed, SokoniPOS, Rack) sell on M-Pesa reconciliation, eTIMS, offline,
stock alerts, loyalty, SMS receipts and owner dashboards. We already lead on M-Pesa proof and weighed goods; these
close the gaps, most valuable first.

| # | Feature | Why | Done when |
|---|---|---|---|
| — | **Review follow-ups** (17 Dec): refund approval (maker-checker), eTIMS Confirmed / Pending / Failed on receipts, realtime instead of polling for the payment list, indexes and a load test, Daraja STK query and reconciliation | Money and compliance controls before more shops | Each item checked by a smoke or load test |
| 10 | **SaaS billing**: invoices per plan, renewals, M-Pesa paybill for subscriptions, reminders, overdue suspension | Get paid without chasing | A shop pays by M-Pesa and its subscription renews by itself |
| 11 | **SaaS backups and service**: nightly backups per shop (off-server copy), restore, update all shops, health watch, delete a shop, shop's own domain | Running many shops safely | Every shop backed up nightly; one button updates all |
| 12 | **Owner dashboard**: today's sales per till and cashier, cash vs M-Pesa, unbacked M-Pesa, top items, low stock, on a phone | Owners buy on "see my shop from anywhere" | A phone-sized page an owner can read in 10 seconds |
| 13 | **Supervisor approvals and shrinkage control**: PIN approval for voids, line deletes, discounts over a limit, returns and price overrides; audit log; cash variance per cashier | Theft and mistakes at the till are the biggest hidden cost | Each sensitive action needs a supervisor PIN and is logged |
| 14 | **Digital receipts**: SMS / WhatsApp receipt with the eTIMS invoice number on request at the till | Customers and KRA verification; saves paper | Cashier enters a phone; receipt arrives with the KRA invoice number |
| 15 | **eTIMS live**: `kenya_compliance` in the image, set up on a KRA sandbox, every receipt signed, failures alerted | Legal requirement for VAT-registered shops | Sandbox invoices verified; failed submissions shown to the accountant |
| 16 | **Loyalty by phone number**: earn and redeem points at the till using ERPNext Loyalty Program | The big chains (Naivas, Carrefour, Quickmart) all run loyalty | Points earned and redeemed in POSNext; balance on the receipt |
| 17 | **Perishables**: batch and expiry at receiving, first-expiry-first-out at the till, near-expiry markdowns, expiry report | Spoilage of dairy, meat and produce eats margin | Near-expiry items show and sell at the markdown price; expiry report |
| 18 | **Automatic reordering**: reorder levels → Material Requests → Purchase Orders to suppliers; low-stock report | Stockouts lose sales; ERPNext already has the engine | Low items produce draft POs grouped by supplier |
| 19 | **Card payments** (PDQ: Pesapal, LOOP or bank) recorded on the sale | Some customers pay by card | Card payments reconcile like M-Pesa |
| 20 | **Linters**: ruff and Frappe Semgrep rules in CI, findings fixed | Code quality and security before more features | CI "Linters" green |

## Later

- Customer display (second screen) and price checker.
- Shelf-label printing from price changes; electronic shelf labels.
- Multi-branch: stock transfers, central price list, branch comparison.
- Online orders / delivery apps feeding the same stock.
- Sales forecasting for reorder quantities.
- Native Android till (offline-first) if browser tills are not enough.
