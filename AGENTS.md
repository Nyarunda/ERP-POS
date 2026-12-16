# AGENTS.md: ERP-POS (Kenyan supermarket POS on ERPNext v15 + POSNext)

Rules for anyone (person or AI agent) changing this repo. This file holds only the rules that apply to every change;
the detail lives in on-demand skills (table below). How existing features work: [docs/SystemGuide/](docs/SystemGuide/README.md);
read `docs/SystemGuide/ExtendingTheSystem.md` before adding a feature. Read this file, then `specs/brief.md`,
`specs/tech-design.md` and `specs/roadmap.md`, before changing anything.

| | |
|---|---|
| Apps | `apps/supermarket_ke` (our Frappe app: M-Pesa till, scale labels, VAT, receipts, eTIMS printing, reports) · `apps/barcode_resolver` (bridge so POSNext reads scale labels) · `posnext_mpesa/` (our patch to BrainWise POSNext, applied at build time) · `platform/pos_control` (the SaaS Control Center, on the admin site only) |
| Stack | Frappe v15.130.1 + ERPNext v15.129.0 + POSNext `version-15` at commit `4314b03`, Python 3.11, Node 20; pinned in `docker/Dockerfile` and `docker/apps.json`; default branch `main` |
| Sites | Local Docker: site `frontend` (demo data, `http://localhost:8080` or `HTTP_PORT`) · Production: one site per shop via `docker/compose.prod.yaml`, or as a service: Control Center at `admin.<platform domain>` building `<shop>.<platform domain>` (`compose.saas*.yaml`) (real sales and money) |
| Tests | `bench --site <site> execute supermarket_ke.tests.smoke.run` (end-to-end, rolled back) · `bench --site <admin> run-tests --app pos_control` and `execute pos_control.tests.e2e.run` (builds and removes a real shop site) · `pytest apps/supermarket_ke/supermarket_ke/tests/test_scale_parser.py` · `node apps/supermarket_ke/supermarket_ke/tests/js/test_builtin_pos.js` · CI (`.github/workflows/ci.yml`) runs all of them plus a full Docker build |
| State | Brownfield. Built quickly before this file existed. The surrounding code is not the convention; this file is |

## Skills: load the one that matches the task

Skills live in [.claude/skills/](.claude/skills/) (Claude Code loads them on demand; other agents open the file).

| Skill | Load before |
|---|---|
| [feature-spec](.claude/skills/feature-spec/SKILL.md) | specifying a feature: requirements, plan, acceptance, user test scripts |
| [pos-data-model](.claude/skills/pos-data-model/SKILL.md) | touching sales, payments, M-Pesa, refunds, stock, items, prices, VAT, eTIMS or the ERPNext ledger |
| [frappe-coding-standard](.claude/skills/frappe-coding-standard/SKILL.md) | writing Python, JS or DocType JSON in `apps/`; whitelisted methods; known hazards |
| [posnext-patch](.claude/skills/posnext-patch/SKILL.md) | changing anything in POSNext (the till screen): the patch, its rebuild, upgrading the pinned commit |
| [build-test](.claude/skills/build-test/SKILL.md) | building, testing, CI, the local test bench or Docker, screenshots, deploying |
| [control-center](.claude/skills/control-center/SKILL.md) | changing `platform/pos_control` (the SaaS Control Center): onboarding, provisioning, plans, suspension, addresses and HTTPS, or the shop side of it in `supermarket_ke` |

## Working tree and git

- Several people and agents may work on this repo. Never edit, stage, commit or revert other people's uncommitted
  files; commit only your own changes.
- Branch before committing (`feature/<slug>`, `fix/<slug>`, `chore/<slug>`), one pull request per feature, base
  `main`. Push and open the PR yourself; **merge only when the owner says "merge"**.
- Never commit secrets: no Daraja keys, passkeys, passwords, tokens, `docker/.env` or `site_config.json` values in
  the repo, chat or docs. Demo-only test values (the demo cashier) live in `demo.py` and are marked as such.
- Do not change `__version__` or the pinned versions unless the task is an upgrade (see `posnext-patch`).

## Universal rules

**Data model.** Sales are ERPNext **Sales Invoices** (POSNext creates them; `is_pos=1`, `update_stock=1`). Money goes
through ERPNext, never by hand: payments are invoice payment rows, returns are return invoices, refunds are
`Mpesa Refund` records closed by an accountant. An M-Pesa amount on a sale must be backed by `Mpesa Till Payment`
receipts (`till/invoice.py`); a receipt is used once. Stock levels come from ERPNext (`Bin` / stock ledger), never a
second copy. Submitted documents are corrected by cancel / return, never by editing. Details: `pos-data-model`.

**Placement.** Our server code goes in `apps/supermarket_ke/supermarket_ke/` (DocTypes and reports in the
`supermarket_ke/` module folder; logic in a module per area: `till/` for M-Pesa, `scale.py`, `stock.py`, `receipt.py`,
`etims.py`). Changes to the till screen go in the POSNext patch (`posnext_mpesa/`), kept as small as possible;
server logic the till needs lives in `supermarket_ke` and is called from the patch, not added to POSNext's Python.
`barcode_resolver` only adapts POSNext to `supermarket_ke`; it holds no logic of its own. The SaaS Control Center
(`platform/pos_control`) never imports `supermarket_ke`: it reaches shop sites only through Frappe's CLI, and what a
shop's site must do for it (owner account, suspension, plan limits) lives in `supermarket_ke`. Extend an existing
module before adding one.

**Frappe style.** Whitelisted methods: a permission check first (`_require_pos_user()` for till calls), type hints
on new code, `methods=["POST"]` for anything that changes data. User-facing strings through `_()` / `__()`. Validate
in `validate`; `on_submit` / `on_cancel` only for side effects. No `frappe.db.commit()` outside callbacks, workers and
setup (and then say why). Plain English for users: short sentences, button names in **bold**, Kenyan context (KES,
M-Pesa, KRA). Details: `frappe-coding-standard`.

**Security.** Guest endpoints only for Safaricom callbacks, which check the till's token (and optionally the caller
IP), and the Control Center's yes/no certificate check (`tls_allowed`). Every Control Center method checks for a
platform admin first. Never trust the till screen for money: amounts and receipt codes are re-checked on the server. Secrets come from
the Mpesa Till's password fields or `docker/.env`, never the repo.

**Build and test.** CI must be green (unit tests, patch applies to the pinned POSNext, Docker build + smoke test,
user-test workbook up to date). Never delete, skip or weaken a test to make it pass. Every acceptance criterion
becomes a smoke-test check or unit test, unless it can only be checked by hand (then it goes in `user-tests.json`).
No real M-Pesa in tests: payments are recorded with `record_payment` or sent to the callback URL with test data.
Details: `build-test`.

## Spec-driven development

Write the spec before building. The spec is a file in the repo, not the chat; every session on a feature starts by
reading it.

**Constitution** (written once, updated when decisions change; read before planning a feature):

| File | Holds |
|---|---|
| `specs/brief.md` | the business: problem, users, what the product must do |
| `specs/tech-design.md` | how requirements are solved: standard ERPNext / POSNext first, custom code only where needed |
| `specs/roadmap.md` | ordered feature list, each with status and done-criteria |
| `AGENTS.md` | project rules (this file) |

**Feature loop**, the same for every feature, in `specs/features/<feature>/` (kebab-case) on branch
`feature/<feature>`:

1. **Spec**: copy `specs/features/_template/`. `requirements.md` (what and why, open questions), `plan.md` (DocTypes,
   fields, modules, patch files, ordered slices), `acceptance.md` (Given/When/Then; each one becomes a test). Add the
   feature to `specs/roadmap.md` as *In progress*. No code before the spec exists; a small fix may have
   `requirements.md` only. Ask the owner only what changes what gets built.
2. **Implement** from the plan, slice by slice; test after each. If the code must deviate, update the spec first.
3. **Test**: tests pass locally and CI is green; list what needs checking by hand on the test site.
4. **Docs**: the module page in `docs/SystemGuide/` ("How to use" for users, plus the technical sections), the app
   README if a module was added, and a `CHANGELOG.md` entry.
5. **User test scripts**: `specs/features/<feature>/user-tests.json`, one script per user scenario covering every
   acceptance criterion and manual check: who (role), where (screen or menu), the data to prepare, numbered steps and
   the expected result, in plain language with no code. Then `python3 scripts/new_user_test_workbook.py` regenerates
   `specs/UserTestScripts.xlsx`. Never edit the workbook by hand.
6. **Finalise**: open the PR; when the owner says "merge", merge it, mark the feature *Done* in `specs/roadmap.md`
   with the PR number, give the deploy commands, and update `tech-design.md` if a design decision changed.

## Checklist before finishing a change

- [ ] Spec (`requirements` / `plan` / `acceptance`) matches what was built
- [ ] Code in the right place: server logic in `supermarket_ke`, till-screen changes in the POSNext patch (small)
- [ ] Whitelisted methods: permission check, POST for writes, typed arguments; strings translatable
- [ ] No hand-made ledger entries, no stored copies of stock or balances, no edited submitted documents
- [ ] POSNext patch still applies to the pinned commit (`git apply --check`); POSNext rebuilt and page cache cleared
- [ ] Tests for new behaviour (smoke check or unit test); tests pass locally; CI green
- [ ] Money, M-Pesa, VAT or eTIMS impact called out for manual testing
- [ ] Docs page, CHANGELOG and roadmap updated
- [ ] `user-tests.json` written and `specs/UserTestScripts.xlsx` regenerated
- [ ] Only your own files committed; no secrets; merged only on the owner's word
