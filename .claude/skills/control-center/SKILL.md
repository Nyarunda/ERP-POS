---
name: control-center
description: Use before changing platform/pos_control (the ERP-POS SaaS Control Center on admin.<platform domain>) or its shop side in supermarket_ke - onboarding, plans, provisioning, suspension, addresses and HTTPS, Docker SaaS mode.
---

# Control Center (platform/pos_control)

Installed only on the admin site. Ported from Stemic Realty's `property_control` (Frappe v16) to Frappe v15; keep the
two close so fixes can move between them. It never imports `supermarket_ke`; it reaches shop sites through Frappe's
CLI (`provisioner._frappe_cli`). User guide and technical detail: `docs/SystemGuide/ControlCenter.md`.

## Modules

| Module | Does |
|---|---|
| `wizard.py` | Onboard a Shop: one transaction through the guarded steps; `suggest_slug` |
| `api.py` | register, claim address, queue, suspend/resume, Record Payment, overview, progress |
| `onboarding.py` | approval, eligibility (`commercial_basis`), environment gate (site_config only) |
| `provisioner.py` | `new-site` (db `pos_<slug>`), readiness check, cleanup, stale jobs; PyMySQL on v15 |
| `plans.py` | `ske_plan` / `ske_max_tills` / `ske_brand` / `ske_support_email` into the shop's site_config |
| `suspension.py` | `pos_suspended` (last on suspend, first on resume) + `pause_scheduler` |
| `welcome.py`, `communications.py` | owner account via `supermarket_ke.first_admin`, welcome email; reserved test addresses never mailed |
| `domains.py` | `tls_allowed` for Caddy (guest yes/no); `public_host` |
| `sites.py` | link an existing site; read a site's config |

Shop side in `supermarket_ke`: `first_admin.py`, `suspension.py` (`before_request`), `plan_limits.py` (POS Profile
`validate`).

## Rules

- `_admin()` first in every whitelisted method (System Manager or Platform Admin).
- Approval fields and job status are written only by their modules (flags), never by a form save.
- New setting: field in `Control Settings` JSON (bump `modified`), add to `config.SETTINGS` if site_config may override
  it; defaults on existing sites come from `setup.fill_new_settings_defaults`.
- Anything new a shop site must do goes in `supermarket_ke` and is called with `bench execute` or read from its
  site_config; a site without the key must behave as before (a shop on its own server).
- Every operation on shop sites goes in `tests/e2e.py` when it can be checked end to end; Frappe tests mock the CLI.
- v15 differences from Realty: Workspace instead of the v16 sidebar, `/app` routes, `except (A, B)`, PyMySQL,
  no `clear_system_settings_cache`, `bench execute` hides a function's own error behind `NameError`.
  `frappe.xcall(method, args, "GET")` posts on v15: use `pos_control.get(method, args)` for GET-only methods.
  A Page and a Workspace must not share a route (the overview is `shops-overview`; the workspace is
  `control-center`). `desktop:home_page` must name a Page. Icons: v15's set (`calendar`, `solid-warning`, ...).
- The admin site skips Frappe's setup wizard (`setup.complete_setup`: Kenya, KES, home = Shops Overview).

## Run

    bench --site admin.localhost run-tests --app pos_control
    bench --site admin.localhost execute pos_control.tests.e2e.run   # needs pos_local_provisioner, environment, root password
    docker compose -f docker/compose.yaml -f docker/compose.saas.yaml up -d   # admin.localhost:8080
