# SaaS Control Center: plan

## Design

- **New app `platform/pos_control`**, a copy of Stemic Realty's `property_control` cut to onboarding, provisioning and
  suspension, renamed (`pm_` settings → `pos_`), changed for Frappe v15 (a Workspace instead of the v16 sidebar,
  `/app` routes, Python 3.11). It never imports `supermarket_ke`; it reaches shop sites only through Frappe's CLI
  (`new-site`, `set-config`, `list-apps`, `drop-site`, `execute`) run by its worker on the same bench, as
  `property_control` does.
- **One bench, one database per shop.** The Docker image already holds every app; the admin site has `pos_control`,
  shop sites have `erpnext pos_next supermarket_ke barcode_resolver`. Workers share the `sites` volume, so a site the
  worker creates is served at once.
- **Routing**: nginx (frappe_docker `frontend`) picks the site from the Host header (`FRAPPE_SITE_NAME_HEADER=$host`).
  Site name = address, so no per-shop nginx config.
- **HTTPS**: Caddy on-demand TLS; before issuing a certificate it asks the Control Center
  (`pos_control.domains.tls_allowed?domain=`) whether the name is the admin site or an Active/Suspended shop. One DNS
  record `*.<domain>` → server. The ask goes to the backend container by a network alias equal to the admin site's name.
- **Shop side (`supermarket_ke`)**: `suspension.py` (before_request, copied from `property_management`) and
  `plan_limits.py` (POS Profile `validate`: enabled tills ≤ `ske_max_tills` in site_config, if set). The Control Center
  writes `ske_plan`, `ske_max_tills`, `ske_brand`, `ske_support_email`, `pos_suspended*` with `set-config`.
- **Eligibility** without billing: Free Trial not ended, **Paid** subscription with a payment reference (the billing
  PR replaces this with paid invoices), or Internal / Demo, approved.

## Changes

| Area | Item | Change |
|---|---|---|
| App | `platform/pos_control/` | New Frappe app (pyproject, hooks, modules.txt, setup) |
| DocTypes | Control Settings (single), Control Platform Domain (table), SaaS Plan, SaaS Client, SaaS Subscription, SaaS Domain, SaaS Provisioning Job | From `property_control`, billing/backup/M-Pesa fields removed; Plan `max_tills`; Subscription `start_type` Free Trial / Paid / Internal / Demo with `payment_reference` |
| Modules | `config.py`, `policy.py`, `onboarding.py`, `wizard.py`, `provisioner.py`, `sites.py`, `suspension.py`, `domains.py` (subdomains + TLS ask), `welcome.py`, `alerts.py`, `api.py`, `setup.py` | Ported; `provisioner` also creates the shop's user and writes plan limits |
| Desk | Workspace *Control Center*, page *Shops Overview* (`/app/shops-overview`, the admin desk's home), `pos_control.bundle.js` (Onboard a Shop dialog, form buttons) | |
| Roles | Platform Admin | Created on install |
| supermarket_ke | `suspension.py`, `plan_limits.py`, hooks | Suspended page; till limit |
| Docker | `Dockerfile` (+ `pos_control`), `apps.json`, `compose.yaml` (`SITE_NAME_HEADER`, worker env), `compose.prod.yaml` (host routing, Caddy on-demand TLS, alias, `POS_DB_ROOT_PASSWORD`), `resources/Caddyfile`, `.env.example` | |
| Tests | `test_policy.py` (pytest, no Frappe); 72 Frappe tests ported from Realty (`run-tests --app pos_control`, CLI mocked); `pos_control/tests/e2e.py` (real build on a bench: onboard → site → owner → plan → suspend → resume → forced failure → drop); smoke "Plan limits (SaaS)" | CI: pytest in Unit tests; Frappe tests and e2e in the Docker job |
| Docs | `docs/SystemGuide/ControlCenter.md`, `Deployment.md` (SaaS server), `README.md`, `platform/pos_control/README.md`, skill `control-center`, AGENTS.md, CHANGELOG, roadmap, brief, tech-design | |

## Slices

1. Spec (this).
2. App skeleton, DocTypes, config/policy + unit tests.
3. Onboarding, wizard, API, desk dialog.
4. Provisioner, plan limits, welcome, suspension (both sides); e2e on the bench.
5. Docker: image, compose host routing, Caddy ask; CI e2e.
6. Docs, user tests, workbook.

## Risks

- **Workers hold the database root password** (needed by `new-site`). Same trade-off as Stemic Realty; environment
  only, documented, a limited MariaDB account recommended.
- **Let's Encrypt limits** (50 new certificates a week per domain): fine for onboarding pace; a wildcard certificate
  via DNS challenge is the later option.
- **Build time**: a shop site with ERPNext takes several minutes; done in the `long` queue, never in a web request.
- No money posted, no change to sales, VAT or eTIMS on shop sites. Existing single-site installs are unchanged
  (host routing is opt-in in the dev Compose file; production file changes are documented in CHANGELOG).
