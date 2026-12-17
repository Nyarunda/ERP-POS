---
name: build-test
description: Use before building, testing, running CI, setting up a local bench or Docker, taking screenshots or deploying ERP-POS.
---

# Build and test

## Docker (how users and CI run it)

```bash
docker compose -f docker/compose.yaml pull           # ghcr.io/nyarunda/erp-pos:main, built and published by CI
docker compose -f docker/compose.yaml up -d          # site "frontend", demo data; HTTP_PORT to change 8080
# ERP_POS_IMAGE=ghcr.io/nyarunda/erp-pos:<branch> or :sha-<7> to try a branch / pin a build
# build locally (code or apps.json changes): -f docker/compose.build.yaml ... up -d --build  (tag erp-pos:local)
docker compose -f docker/compose.yaml logs -f create-site
docker compose -f docker/compose.yaml exec backend bench --site frontend execute supermarket_ke.demo.setup
docker compose -f docker/compose.yaml exec backend bench --site frontend execute supermarket_ke.tests.smoke.run
```

Image layers (keep them this way): `core` (Frappe, ERPNext, patched POSNext) → `ours` (our apps) → final stage
copying core's big directories as separate layers, then ours; so our code changes produce small layers. Never copy
our apps before the POSNext build. CI publishes only after every check passes.

Servers: `docker/server/install.sh` (fresh Ubuntu/Debian, as root; secure-server.sh, /opt/erp-pos, docker/.env with
random secrets, start, `erp-pos` command). Test changes with `shellcheck` and by sourcing it (`write_env`,
`compose_files`); it runs `main` only when executed.

Production: `docker compose -f docker/compose.yaml -f docker/compose.prod.yaml --env-file docker/.env ...`
(Caddy HTTPS, secrets from `.env`, backups). On Windows, set `$env:HTTP_PORT` if 8080 is reserved; the repo forces LF
line endings.

## Tests

| Test | Command | Covers |
|---|---|---|
| Smoke (end-to-end, rolled back, HTML report in the site's private files) | `bench --site <site> execute supermarket_ke.tests.smoke.run` | Scale labels, M-Pesa rules, VAT, returns/refunds, report, receipt, callback security |
| Scale parser | `cd apps/supermarket_ke && python -m pytest supermarket_ke/tests/test_scale_parser.py` | Label parsing |
| Built-in POS script | `node apps/supermarket_ke/supermarket_ke/tests/js/test_builtin_pos.js` | `pos_supermarket_ke.js` |
| User-test workbook | `python3 scripts/new_user_test_workbook.py --check` | Workbook matches the JSON |
| Browser | Playwright as `cashier@duka.test` on `/pos` | Till screen; write results into user test scripts |

Add new server checks to `smoke.py` as a section function in `SECTIONS`; it must not depend on the shop's prices or
promotions and must leave no data (it rolls back).

## CI (`.github/workflows/ci.yml`)

Jobs: Unit tests (pytest, Node harness, syntax, Compose config, workbook check) · POSNext patch applies (pinned must
pass; newest `version-15` early warning, weekly) · Docker build + smoke test (uploads the smoke report as an
artifact). All must be green before merge.

## A local test bench without Docker (agents)

Docker Hub may be blocked in agent sandboxes. Then: MariaDB + Redis from apt, `pip install frappe-bench`,
`bench init --frappe-branch v15.130.1 --skip-assets`, clone `erpnext` (v15.129.0) and POSNext (pinned commit, apply
the patch) into `apps/`, `pip install -e` each app, write `sites/apps.txt`, `bench new-site ... --install-app ...`,
then `supermarket_ke.demo.setup`. Build POSNext's screen with `cd apps/pos_next/POS && npm install && npm run build`;
symlink `sites/assets/pos_next` to `apps/pos_next/pos_next/public`. `bench serve --port 8000` and Playwright give a
real browser test.

## Deploying an update to a shop

`git pull`, `build`, `up -d` (create-site runs `migrate` on an existing site); then the smoke test; then the user test
scripts listed in the PR.
