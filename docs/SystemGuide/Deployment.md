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

## A new server in one command (Contabo or any VPS)

**1. SSH login with a key, from your Windows PC** (PowerShell; once per PC):

```powershell
ssh-keygen -t ed25519                     # press Enter at each question
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh root@<server-ip> "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

The second line asks for the root password from the provider's email, for the last time.

**2. DNS.** One service, many shops: a record `*.<domain>`. One shop: a record for its address. Both point to the
server's IP. With Cloudflare, proxied (orange) is fine with SSL/TLS mode *Full*. Switch to *Full (strict)* once the
sites load over HTTPS. Keep **Bot Fight Mode** off, or Safaricom's callbacks can be blocked.

**3. Install**, on the server as root:

```bash
ssh root@<server-ip>
bash <(curl -fsSL https://raw.githubusercontent.com/Nyarunda/ERP-POS/main/docker/server/install.sh)
```

It asks:
- **saas** (Control Center at `admin.<domain>`, shops at `<name>.<domain>`) or **single** (one shop);
- the domain;
- an email for HTTPS;
- which image to run (pin a `sha-…` for a client).

Then it does the rest:
- secures the server (`secure-server.sh`: updates, firewall 22/80/443, fail2ban, admin user `erpadmin`, SSH keys
  only, Docker, swap);
- writes `docker/.env` with random passwords;
- starts ERP-POS and waits for the site.

From then on, sign in as `ssh erpadmin@<server-ip>`. Root and passwords are refused. Keep the first window open
until that works.

**4. Every day after:**

| Command | Does |
|---|---|
| `erp-pos status` | What is running |
| `erp-pos logs backend` | Follow a service's logs |
| `erp-pos update` | The newest code (pulled as the folder's owner, so root or `erpadmin` both work), then the image in `docker/.env` (`ERP_POS_IMAGE`); sites migrate |
| `erp-pos backup` | Back up every site now |
| `erp-pos bench --site all list-apps` | Any bench command |

The Administrator password is in `/opt/erp-pos/docker/.env` (`sudo grep ADMIN_PASSWORD …`). Keep it in a password
manager.

**Behind Cloudflare**, on each **Mpesa Till** set **Proxies in Front of ERPNext** to **3** (Cloudflare, Caddy, nginx).
Copy the backups off the server (or turn on the provider's backup add-on) until per-shop off-site backups exist.

**If sales feel slow** (more than 2 seconds from **Complete Payment** to an empty cart):
- `docker stats --no-stream`: a container near 100% CPU, or memory at its limit, is the cause.
- `cat /proc/loadavg` and `top` (the `st` value): steal above 10% means the VPS host is overloaded; ask the
  provider to move it or pick a bigger plan.
- The database cache is `DB_BUFFER_POOL_SIZE` in `docker/.env` (default 1G); after changing it run `erp-pos update`.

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
