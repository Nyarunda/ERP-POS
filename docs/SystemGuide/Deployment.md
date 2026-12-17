# Deployment, upgrades and tests

## How to use

See the repository `README.md` for the exact commands:
- **Local:** `docker compose -f docker/compose.yaml pull`, then `up -d`. The image is downloaded ready-made from
  `ghcr.io/nyarunda/erp-pos`, which CI builds, tests and publishes. The site `frontend` gets demo data and a cashier
  login.
- **Production:** copy `docker/.env.example` to `docker/.env` and fill it in, then run with `compose.prod.yaml`. You
  get HTTPS through Caddy, daily backups kept 7 days, and automatic restarts.
- **Check a site:** run `bench --site <site> execute supermarket_ke.tests.smoke.run`. It ends with PASSED or FAILED
  and saves a printable report (search **File** for `smoke-test`).
- **Update:** `git pull`, `pull`, `up -d`; the site is migrated automatically. Then run the smoke test. On a server,
  pin a tested build in `docker/.env` (`ERP_POS_IMAGE=ghcr.io/nyarunda/erp-pos:sha-<commit>`) and change it to update.
- **Build it yourself** (changing code or `docker/apps.json`): add `-f docker/compose.build.yaml` and `--build`.
- **As a service:** add `compose.saas.yaml`, plus `compose.saas-prod.yaml` on a server. The Control Center
  (`admin.<domain>`) builds a site per shop; see [ControlCenter.md](ControlCenter.md) and the README. On
  `up -d` the Control Center **and every shop** are migrated (`bench --site all migrate`).

## Technical

- Versions pinned in `docker/Dockerfile` (`FRAPPE_VERSION`, `POSNEXT_COMMIT`) and `docker/apps.json` (ERPNext).
- Image: `docker/Dockerfile` has three stages. `core` is Frappe, ERPNext and the patched, built POSNext. `ours` is our
  three apps. The final stage copies core's big pieces as separate layers, then ours. So a change to our apps changes
  only small layers, and a pull downloads only those. CI builds with a layer cache (GitHub Actions cache) and, after
  every check passes, publishes `ghcr.io/nyarunda/erp-pos:sha-<commit>` and `:<branch>` (`:main` from `main`).
- CI: unit tests, patch check, Docker build + smoke test, workbook check; then SaaS mode on the same stack: sites
  served by address, the certificate check, the 72 Control Center tests and a real shop build (`e2e.py`). Skill
  `build-test`.
- SaaS Compose: `compose.saas.yaml` sets `FRAPPE_SITE_NAME_HEADER=$host`, gives the workers `POS_DB_ROOT_PASSWORD`,
  aliases the backend as the admin site (for Caddy's ask) and creates or migrates the admin site with the
  provisioner settings. `compose.saas-prod.yaml` runs Caddy with `docker/resources/Caddyfile` (on-demand TLS).
