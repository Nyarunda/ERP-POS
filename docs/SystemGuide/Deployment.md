# Deployment, upgrades and tests

## How to use

See the repository `README.md` for the exact commands:
- **Local:** `docker compose -f docker/compose.yaml build`, then `up -d`. The site `frontend` gets demo data and a
  cashier login.
- **Production:** copy `docker/.env.example` to `docker/.env` and fill it in, then run with `compose.prod.yaml`. You
  get HTTPS through Caddy, daily backups kept 7 days, and automatic restarts.
- **Check a site:** run `bench --site <site> execute supermarket_ke.tests.smoke.run`. It ends with PASSED or FAILED
  and saves a printable report (search **File** for `smoke-test`).
- **Update:** `git pull`, `build`, `up -d`; the site is migrated automatically. Then run the smoke test.
- **As a service:** add `compose.saas.yaml`, plus `compose.saas-prod.yaml` on a server. The Control Center
  (`admin.<domain>`) builds a site per shop; see [ControlCenter.md](ControlCenter.md) and the README. On
  `up -d` the Control Center **and every shop** are migrated (`bench --site all migrate`).

## Technical

- Versions pinned in `docker/Dockerfile` (`FRAPPE_VERSION`, `POSNEXT_COMMIT`) and `docker/apps.json` (ERPNext).
- CI: unit tests, patch check, Docker build + smoke test, workbook check; then SaaS mode on the same stack: sites
  served by address, the certificate check, the 72 Control Center tests and a real shop build (`e2e.py`). Skill
  `build-test`.
- SaaS Compose: `compose.saas.yaml` sets `FRAPPE_SITE_NAME_HEADER=$host`, gives the workers `POS_DB_ROOT_PASSWORD`,
  aliases the backend as the admin site (for Caddy's ask) and creates or migrates the admin site with the
  provisioner settings. `compose.saas-prod.yaml` runs Caddy with `docker/resources/Caddyfile` (on-demand TLS).
