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

## Technical

- Versions pinned in `docker/Dockerfile` (`FRAPPE_VERSION`, `POSNEXT_COMMIT`) and `docker/apps.json` (ERPNext).
- CI: unit tests, patch check, Docker build + smoke test, workbook check. Skill `build-test`.
