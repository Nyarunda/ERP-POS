# Control Center (ERP-POS as a service)

The Control Center runs on its own site, `admin.<platform domain>`. From there we onboard a shop, and it builds the
shop's own site at `<address>.<platform domain>` on the same server. The site has its own database, ERPNext, the till
(POSNext), M-Pesa, scale labels and Kenyan VAT.

## How to use

**Before the first shop (once).**
- Open **Control Settings**.
  - **Platform** tab: the **Platform Domain**, for example `dukapos.co.ke`.
  - **Communications** tab: your brand name, support email and phone. Shops see these in emails and on the
    suspended page.
- Open **Plans**. Check the starting plans and change prices or tills as you like:

  | Plan | Price a month | Tills |
  |---|---|---|
  | Starter | KES 2,500 | 1 |
  | Business | KES 6,000 | 3 |
  | Chain | KES 15,000 | 10 |

  **Tills** is how many enabled tills (POS Profiles) a shop on the plan may have. Use 0 for no limit.
- Set up a default outgoing **Email Account**, or welcome emails cannot be sent.

**Onboard a shop.** The admin site opens on **Shops Overview** (also under **Control Center**); click **Onboard a Shop**.
1. Enter the shop's name, the owner's email and phone. The **Address** is suggested from the name
   (`Mama Mboga Supermarket` → `mama-mboga`) and checked as you type.
2. Choose the **plan**.
3. Choose how the shop starts:
   - **Free trial**: give the number of days (14 by default).
   - **Paid now**: give the months paid for, how they paid and the M-Pesa code.
   - **Internal / demo**: no billing.
4. Choose what happens next:
   - **Approve and build the site now**.
   - **Send to another admin to approve**.
   - **Save as a draft**.
5. Click **Onboard Shop**.

The site takes 5 to 15 minutes to build, in the background. The shop's page shows the progress and refreshes by
itself. When the site is ready, the owner gets an email with their address, the till's address (`/pos`) and a link to
set their password. They then finish the ERPNext setup wizard and add their items, tills, cashiers and M-Pesa till.

**If a build fails.** The shop shows **Failed** with the reason. Half-made sites are removed by themselves. Fix the
cause, then click **Actions > Retry Provisioning**. Platform admins also get an alert in the bell.

**When a shop pays.** Open its **Subscription** and click **Billing > Record Payment**. Enter the months, the amount and
the M-Pesa code. The subscription becomes **Active** and runs on from where it ended.

**Change a shop's plan.** Open the subscription and change **Plan**, then save. The shop's site gets the new number
of tills within a minute. **Actions > Apply Plan to Site** on the shop does it at once.

**Suspend or resume a shop.** Open the shop and click **Actions > Suspend**, choosing a reason. Every page and the
till then show "This service is suspended", with your contact details. Its records stay safe. **Actions > Resume**
opens it again at once.

**Find a shop's site.** **Open Site** on the shop shows its address, the till, its database and the Administrator
password (**Show Password**).

## What the shop sees

- **Too many tills.** Adding or enabling a till beyond the plan shows: "Your plan (Starter) allows 1 till(s) … Disable
  a till, or contact <brand> to upgrade."
- **Suspended.** Every page and the till show the suspended page; the till's actions fail with the same message.

## Not yet

These come in later releases (roadmap #10 and #11):
- invoices, M-Pesa paybill for subscriptions and reminders;
- backups per shop and restoring them;
- updating all shops in one go, and health checks;
- deleting a shop;
- a shop's own domain.

Until then, record payments by hand. Backups come from the server's daily backup service (`compose.prod.yaml`),
which backs up every site.

## Technical

**App.** `platform/pos_control` was ported from Stemic Realty's `property_control`. It runs on Frappe v15 and is
installed only on the admin site. It never imports `supermarket_ke`. It reaches shop sites only through Frappe's CLI
(`new-site`, `set-config`, `list-apps`, `execute`, `drop-site`), run by a background worker on the same bench.

**Records.**

| Record | What it holds |
|---|---|
| SaaS Client | The shop. Named by its address; status Draft → Pending Approval → Approved → Pending → Provisioning → Active ⇄ Suspended, or Failed / Rejected |
| SaaS Plan | `max_tills` and the monthly price |
| SaaS Subscription | Trial / Active / Past Due / Grace / Suspended / Cancelled; `billing_exception` (Free Trial, Internal / Demo); `external_payment_ref` (Record Payment) |
| SaaS Domain | The shop's address |
| SaaS Provisioning Job | One per site build, with an idempotency key |
| Control Settings | Defaults, branding and platform settings |

**Who may get a site** (`onboarding.py`). A site is built only when all of these hold. The provisioner checks them
again, on locked rows:
- the shop is approved;
- it has a running free trial, an Active subscription with a recorded payment that has not ended, or an approved
  internal / demo subscription;
- `pos_provision_environment` and `pos_provision_allowed_benches` in the admin site's `site_config.json` allow this
  bench. In production, the platform domain must not still be `example.com`.

**Building a site** (`provisioner.py`).
- The site is `<slug>.<platform domain>` with database `pos_<slug>`. It refuses to overwrite an existing site or
  database.
- It installs `pos_site_apps` and checks that every app is listed.
- It sets `host_name` (https), writes the plan (`plans.py`: `ske_plan`, `ske_max_tills`, `ske_brand`,
  `ske_support_email`) and makes `site_config.json` readable only by the bench user.
- It then creates the owner (`supermarket_ke.first_admin.create`) and emails the welcome (`welcome.py`).
- A failure drops the half-made site. A job stuck for 90 minutes is failed and cleaned up (`process_queue`, every 5
  minutes).

**Settings** (admin `site_config.json` wins over Control Settings).

| Key | Meaning |
|---|---|
| `pos_platform_domain` | The platform domain |
| `pos_site_domain` | Empty, or `localhost` for local trials |
| `pos_site_apps` | Apps installed on each shop site |
| `pos_bench_path` | The bench to build sites in |
| `pos_local_provisioner` | 1 to build sites on this server |
| `pos_mariadb_user_host_login_scope` | `%` in Docker |

Secrets come only from the environment: `POS_DB_ROOT_PASSWORD` (and `POS_DB_ROOT_USERNAME`), or `site_config` in
development.

**Suspension** (`suspension.py`). The Control Center writes `pos_suspension`, `pos_suspended_message`, `pos_support_email` and
`pause_scheduler`, then `pos_suspended` last. On the shop's site, `supermarket_ke.suspension.check`
(`before_request`) answers 503: an HTML page, or JSON for `/api/`. Resume clears `pos_suspended` first. The status
only changes if the site really did.

**Till limit.** `supermarket_ke.plan_limits.validate_pos_profile` (POS Profile `validate`) counts enabled profiles
against `ske_max_tills`. A site without the key (a shop on its own server) has no limit.

**Addresses and HTTPS** (`domains.py`, `docker/compose.saas*.yaml`, `docker/resources/Caddyfile`).
- nginx picks the site from the Host header (`FRAPPE_SITE_NAME_HEADER=$host`). The site folder is named after the
  address, so no per-shop configuration is needed.
- Caddy issues a certificate on an address's first visit, after asking
  `pos_control.domains.tls_allowed?domain=` (guest, 200 or 404). It says yes for the admin site and for Active or
  Suspended shops.
- Caddy reaches the Control Center at `http://<admin site>:8000`, through a network alias on the backend container.

**Tests.**
- `pos_control/tests/test_policy.py` (pytest).
- 72 Frappe tests (`bench --site <admin> run-tests --app pos_control`).
- `pos_control/tests/e2e.py` builds and removes a real shop site: 26 checks.
- The shop smoke test section "Plan limits (SaaS)".
- CI runs them all inside Docker.
