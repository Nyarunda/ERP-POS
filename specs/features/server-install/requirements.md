# A new server in one command: requirements

*Branch `feature/server-install`. A deployment tool: requirements only.*

## Why

The first client goes live on a new Contabo VPS (root login with a password, no firewall, no Docker). Setting it up
by hand takes many steps and is easy to get wrong; the owner asked for SSH login and the setup to be in git.

## What

1. `docker/server/secure-server.sh`: updates and automatic security updates; admin user `erpadmin` with sudo and
   root's SSH keys; firewall with only 22, 80, 443; fail2ban for SSH; SSH keys only and no root login, **only when
   the admin user has a key** (never locks anyone out); Docker with log rotation; 4 GB swap; Nairobi time. Safe to
   run again.
2. `docker/server/install.sh` (as root, also via `bash <(curl …)`): clones to `/opt/erp-pos`, runs 1, asks mode
   (saas / single), domain, email and image tag (or takes them from the environment), writes `docker/.env` (mode 600,
   32-character random passwords), pulls, starts, waits for site creation and fails loudly if it fails, installs
   `erp-pos`. Running it again keeps `docker/.env`.
3. `docker/server/erp-pos`: status, logs, update (git pull, image pull, up), backup, bench.
4. Guide: SSH keys from Windows, DNS, Cloudflare settings (Full → Full strict, Bot Fight Mode off, M-Pesa proxies 3).

## Checked by

`shellcheck` (CI); sourcing `install.sh` to check `write_env` for both modes, the domain check and that both Compose
file sets are valid. Running it on a real server is a manual check (user test 1).
