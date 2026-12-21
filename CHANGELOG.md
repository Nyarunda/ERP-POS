# Changelog

Newest first. One entry per merged pull request: what changed for users, then anything to do after deploying.

## 2026-12-21

- **`erp-pos update` repairs root-owned git files** (PR #12): an update run as root before PR #10 left files in
  `.git` that `erpadmin` could not write ("insufficient permission for adding an object"); the command now gives them
  back before pulling. *After deploy:* on the existing VPS run once `chown -R erpadmin:erpadmin /opt/erp-pos`, then
  `erp-pos update`.
- **Weighed returns, VAT per line, updates between sales** (PR #11):
  - Weighed goods can be returned in part or whole (0.9 kg, 0.4 kg); the return no longer rounds to 1 kg and
    over-refunds.
  - The till shows each line's VAT from the item's tax template: exempt meat and vegetables show none, as on the receipt
    (the screen showed 16% on everything).
  - A new version of the till waits until the cart is empty before reloading (it reloaded mid-sale after an update).
  *After deploy:* `erp-pos update` outside trading hours: tills on the old screen reload once more the old way; after
  that, updates wait for an empty cart. Cashiers reload `/pos`.
- **`erp-pos update` works as root** (PR #10): it pulled with git as root and stopped with "dubious ownership" on a
  folder the installer gave to `erpadmin`; it now pulls as the folder's owner. A mistyped command says "unknown
  command". *After deploy:* on an existing server run `git -C /opt/erp-pos pull` as `erpadmin` once (or
  `git config --global --add safe.directory /opt/erp-pos` as root) so the new `erp-pos` arrives; after that
  `erp-pos update` works as root.

## 2026-12-20

- **Installer asks again on an empty answer** (PR #7): an empty answer to a question without a default (the domain,
  the email) is asked again, up to 5 times, instead of stopping the install. *After deploy:* nothing; used on the next
  install.
- **End-of-Day report prints without QZ Tray** (PR #9): **Print EOD Report** opens the report in the browser's print
  dialog when QZ Tray is not set up (it always failed with "check QZ Tray" before); times on the report are to the
  minute. *After deploy:* `erp-pos update`; cashiers reload `/pos`. Allow pop-ups for the shop's address in the till's
  browser.
- **Till fixes from an end-to-end test** (PR #8):
  - Loose and other non-stock goods scanned by barcode or scale label go in at their weight; they were refused above 1.
  - Typing a weight such as 0.85 keeps the cart line (it was deleted at the first "0").
  - The payment window stays open with **Processing...** until the sale is saved, so the old cart and **Checkout** can
    no longer be used while it saves (a double-charge risk).
  - Returned goods show on the item list straight away; Close Shift shows each sale's real time.
  - Cash quick amounts follow Kenyan notes (240 → 240, 300, 500, 1000); a 500 or 1000 note no longer asks
    "Large Overpayment".
  - The payment window shows the same Subtotal and VAT as the cart; opening a shift no longer stops with a script error.
  - No more hourly "BrainWise Branding - Missing Signature" in the Error Log.
  - Production database cache: 1 GB by default (`DB_BUFFER_POOL_SIZE` in `docker/.env`).

  *After deploy:* `erp-pos update` (pulls the new image; migrate signs the branding settings). Cashiers reload `/pos`.

## 2026-12-17 (afternoon)

- **A new server in one command** (PR #6): `docker/server/install.sh` secures a fresh
  Ubuntu/Debian server (updates, firewall 22/80/443, fail2ban, admin user, SSH keys only, Docker, swap), writes
  `docker/.env` with random passwords, starts ERP-POS as a service or for one shop, and adds the `erp-pos` command.
  Guide: Deployment.md, *A new server in one command*. Also: two Control Center tests no longer depend on timing or on
  the container's environment. *After deploy:* nothing for existing servers.

## 2026-12-17

- **M-Pesa go-live fixes** (PR #5):
  - No callback is lost: every message from Safaricom is saved first (**Mpesa Callback Log**), then processed;
    failures are retried every 5 minutes, with an alert after 10 attempts.
  - A paid STK prompt is recorded even when its callback arrives before the request is saved.
  - An unanswered prompt shows **No Callback** instead of Failed.
  - Amounts that are not positive numbers are flagged, never saved as KES 0.
  - Cashiers see payments and send prompts only on their own tills.
  - STK prompts are rate-limited.

  *After deploy:* migrate runs on start. List each till's cashiers under **POS Profile > Applicable for Users**.
- **Ready-made image** (PR #4): no more hour-long builds. GitHub builds, tests and publishes the
  image (`ghcr.io/nyarunda/erp-pos`), and Docker downloads it; updates download only what changed. *After deploy:*
  use `pull` instead of `build` (README). On a server, pin a build with `ERP_POS_IMAGE` in `docker/.env`. To build
  locally, add `-f docker/compose.build.yaml`.
- **SaaS Control Center** (PR #3): ERP-POS as a service. A Control Center at
  `admin.<platform domain>` (`platform/pos_control`) onboards a shop in one form and builds its own site at
  `<shop>.<platform domain>` (own database, ERPNext, POSNext, supermarket_ke). Plans limit the number of tills;
  free trial, paid (Record Payment) or internal; approval; Retry; Suspend / Resume (every page and the till show
  "service suspended"); welcome email with a set-password link; HTTPS per shop by Caddy. Shop sites refuse tills beyond
  their plan. *After deploy:* nothing changes for an existing single-shop install. To run as a service, see the
  README's *As a service (SaaS)* (new Compose files, `docker/.env` keys, wildcard DNS) and set the platform domain.

## 2026-12-16

- **Stock at the till** (PR #2): every stock item on POSNext's item list shows what is left
  in the till's warehouse with its unit (**0.735 Kg left**, **24 Nos left**, **Out of stock**), no longer rounded
  down; amber *Low* from each item's re-order level, or the new **Low Stock Level** in *Supermarket POS Settings*
  (default 10). Demo sites get four stock items with opening stock. *After deploy:* rebuild the image and `up -d`
  (migrate runs; the POSNext patch is rebuilt); on demo sites run `supermarket_ke.demo.setup` again.
- **Working rules and specs** (PR #1, no code changes): `AGENTS.md`, the constitution (`specs/brief.md`,
  `tech-design.md`, `roadmap.md` with the competitive roadmap), the feature template, skills in `.claude/skills/`,
  the system guide (`docs/SystemGuide/`), user test scripts for features already built, and
  `specs/UserTestScripts.xlsx` (built by `scripts/new_user_test_workbook.py`, checked in CI).

## 2026-12-14 (direct commits, before the spec loop)

- **End-of-Day report fix** (6ba1863): POSNext's shift-closing report failed with "Unknown column 'address'"; it now
  prints, with the POS Profile's company address. *After deploy:* rebuild and `up -d` (migrate runs).
- **Smoke test report** (b0f7fae, abe4c4d): every section runs, a clear PASSED / FAILED summary, a printable HTML
  report in the site's files; independent of the shop's prices and promotions.
- **Production, CI, reconciliation, refunds, security, cashier fix** (2b7b7a7): pinned versions; M-Pesa Till
  Reconciliation report; Mpesa Refund from M-Pesa returns; caller IP check, token regeneration, sandbox simulation;
  POSNext prints with the POS Profile format and waits for eTIMS, auto-add on; cashiers can complete sales (select on
  Account); demo cashier; `compose.prod.yaml` with HTTPS and backups; GitHub Actions. *After deploy:* migrate;
  run `supermarket_ke.demo.setup` once on demo sites.
- **Docker fixes for Windows** (4a8bdcf, 8b102d2, 1f7c88f, a781d6a, 14cc1df, ca2f5a0): LF line endings, `HTTP_PORT`,
  site creation command, app list, local image build, POSNext install.
- **First release** (e14efa6): `supermarket_ke` (M-Pesa till with C2B/STK and receipt checking, scale labels, Kenyan
  VAT, 80 mm receipt, eTIMS print status), `barcode_resolver`, the POSNext M-Pesa patch, Docker setup with demo data.
