# Changelog

Newest first. One entry per merged pull request: what changed for users, then anything to do after deploying.

## Unreleased

- **Working rules and specs** (this PR, no code changes): `AGENTS.md`, the constitution (`specs/brief.md`,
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
