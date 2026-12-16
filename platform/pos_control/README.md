# Stemic Realty Control Center (`pos_control`)

*Stemic Realty — Manage Properties. Automate Operations. Grow Revenue.*

A separate **Frappe v16** app for the platform's admin site (`admin.<platform domain>`). It onboards property
management companies onto their own Property Management sites: registers each company, puts it on a plan, starts a
free trial or records its first payment, approves it, builds its site (its own database), gives it an address and
optionally its own domain, emails its manager a set-password link, and can suspend and resume it.

**Install it on the admin site only, never on a company's site.** Each company's site has ERPNext and
Property Management (`property_management`, this repository's main app) and nothing from here.

It started as a port of Stemic Schools' Control Center (`Nyarunda/schoolERP`, `platform/stemic_control`), renamed for
property companies: onboarding, subscription billing and M-Pesa matching, company emails and SMS, backups, service
automation, deletion and the public demo. Licences, agents, ERPNext books and eTIMS are not here (see "Not here yet").

## Domains

| Address | What it is |
| --- | --- |
| `stemicrealty.com` | Marketing website |
| `admin.stemicrealty.com` | This Control Center |
| `demo.stemicrealty.com` | Product demonstration |
| `api.stemicrealty.com`, `docs.stemicrealty.com` | API gateway and documentation (later) |
| `<company>.stemicrealty.com` | Each property management company's own site |

`admin`, `www`, `api`, `demo`, `docs` and the other reserved names can never be a company's address. Companies can
also use their own domain (see Custom domains).

The platform domain is `stemicrealty.com` by default. To confirm it, or to add another: **Control Settings > Platform >
Platform Domains**, tick **Offered for new companies** and **Default**, save, then **Check Domains** (it should say
*Ready*). `pos_platform_domain` in the admin site's `site_config.json` overrides it.

The domain needs, once: SSL/TLS **Full (strict)** in Cloudflare, a wildcard DNS record `*` pointing at the server
(Proxied), and its Cloudflare Origin Certificate saved on the server (`server/README.md`).

## Onboarding a company (one form)

**Onboard a Company** (the Control Center page's main button, and the Companies list) does in one step what would take
five forms: it registers the company, reserves `<address>.<platform domain>`, puts it on a plan, starts its **free
trial** (or invoices and records its **first payment**, or marks it **internal / demo**), claims its own domain if it
has one, and approves it and queues its site. Every step goes through the same guarded function an operator would
press by hand (`pos_control/wizard.py`), in one transaction: if any step is refused, nothing is kept and the form
says which step and why. Choose "Send to another admin to approve" to keep four-eyes approval, or "Save as a draft".

Defaults (plan, trial length, how companies usually start, build straight away) are in **Control Settings >
Onboarding**.

When the site is built, the company's contact email gets its address, username and a one-time link to set their own
password (`welcome.py`; the link comes from `property_management.first_admin` on the new site, valid 24 hours). The
user is a **Property Manager** and **System Manager** on their site. No password is ever emailed.

**A company that already runs Property Management** on this bench (a site made by hand, such as the first customer's)
is linked rather than rebuilt: approve it, then **Actions > Link Existing Site** on the company.

## Who may get a site (`onboarding.py`)

A site is built only when all three hold; anything else is refused by default:

1. **Approved.** A platform admin (System Manager or Platform Admin) approves the company. The approval fields are
   written only by the approval actions, never by a form save or REST.
2. **Commercially eligible.** One of its subscriptions is Active with a paid SaaS Invoice, an operator-approved Free
   Trial that has not ended, or an operator-approved Internal / Demo subscription.
3. **Authorised environment.** From the admin site's `site_config.json` only:
   - `pos_provision_environment`: `production`, `staging` or `development`;
   - `pos_provision_allowed_benches`: the bench paths sites may be built in.

   A production provisioner refuses `.localhost` sites.

Queue Provisioning checks the first two at once; the provisioner checks all three again, on locked rows, before it
runs anything. A refused job is marked Failed with the reason.

**Status model.** Company: Draft → Pending Approval → Approved (or Rejected) → Pending (job queued) → Provisioning →
Active, or Failed; Active ↔ Suspended. Job: Queued → Running → Succeeded / Failed (retry with a new job).
Domain: the company's own `<address>.<platform domain>` is Verified when claimed; a custom domain stays Pending
Verification until its TXT record `_pm-verification.<hostname>` holds the token shown when it was claimed.

## Building sites (`provisioner.py`)

The local provisioner runs Frappe's own CLI on this bench in a background worker: `new-site <address>.<site domain>`
with its own database `pos_<address>` and the apps in Control Settings > Platform (default ERPNext and Property
Management), checks the site answers with every app, gives it its https address, keeps its `site_config.json` readable
by the bench user only, stores its Administrator password encrypted, makes its address live, and sends the welcome.
A failed build removes what it half made. A job left Running by a dead worker is failed after 90 minutes.

Admin site `site_config.json` (development; production secrets: see Secrets):

| Key | Default | Purpose |
| --- | --- | --- |
| `pos_local_provisioner` | 0 | 1 to build sites on this bench |
| `pos_site_domain` | `localhost` | Sites are named `<address>.<this>`; set it to the platform domain in production |
| `pos_site_apps` | `erpnext`, `property_management` | Apps installed on each company site |
| `pos_bench_path` | this bench | Where sites are built |
| `pos_db_root_password` / `pos_db_root_username` | — / `root` | The MariaDB account that creates company databases |
| `pos_mariadb_user_host_login_scope` | Frappe's | `%` when MariaDB runs in a container |
| `pos_provision_environment`, `pos_provision_allowed_benches` | — | Where this provisioner may build (required) |
| `pos_platform_domain` | the Default in Control Settings | Overrides the platform domain |
| `pos_dns_over_https` | Cloudflare | DNS-over-HTTPS resolver for verifying custom domains |

## Suspending and resuming

**Actions > Suspend** on a company stops its site: `pos_suspended` in the site's `site_config.json` makes every request
(desk, API, sign-in, tenant and owner portals) answer *503 This service is paused*
(`property_management/suspension.py`, a `before_request` hook that does nothing on a site never suspended), and its
scheduler is paused so no rent invoices, reminders or late fees go out. The page shows the reason, what is owed and how
to pay. **Resume** reverses it. The Control Center records the new status only once the site has really changed. The
company is emailed both times (Control Settings > Communications).

## Paid starts: invoices and payments (`billing.py`)

Invoice = plan price × months (minus a discount); payments against it (M-Pesa code, bank reference...; each reference
once per mode). Fully paid: the subscription runs to the end of the invoiced period and becomes Active. Cancelling a
payment reverses that. Daily: unpaid invoices past their due date become Overdue, and Active subscriptions whose
period has ended become Past Due. A daily ledger check alerts the platform admins if an invoice disagrees with its
payments.

Automatic (Control Settings): the next period is invoiced **Renewal notice days** (30) before a paying subscription
ends; a free trial gets its first invoice **7 days** before it ends and a reminder 3 days before (Onboarding tab).
Internal / Demo companies are never invoiced.

## What companies are told (`communications.py`)

By email, through the default outgoing Email Account, after the record that caused it is committed: site ready
(welcome), invoice issued, payment received (a receipt with the balance), invoice overdue, trial ending, suspended and
resumed. With **Text companies (SMS)** on, the same events also go as a short SMS to the company's contact phone
through the gateway in SMS Settings (Africa's Talking or any HTTP gateway). Each can be switched off (Control
Settings > Communications), and **Preview** shows each email with sample data.
Every message is kept as a **SaaS Communication** (Sent, Failed with the reason, or Skipped), which also stops the same
invoice or payment being announced twice. Platform admins get a one-line copy of each in their bell, and a note when a
company registers. Addresses on reserved test domains (`.test`, `example.com`, ...) are never mailed.

## M-Pesa payments from companies (`mpesa.py`)

Companies pay to your Paybill or Till and type the **invoice number** (or their company address, e.g. `riverside`) as
the account. Safaricom reports each payment (Daraja C2B); it is kept as an **M-Pesa Receipt** and recorded as a
payment on that invoice (oldest unpaid invoices first for a company address), which renews the subscription and sends
the receipt. Receipts that match nothing, and money left over, wait under **Billing > M-Pesa Receipts** with **Apply to
Invoice** or **Ignore**, and admins are told. Set it up in Control Settings > Billing > M-Pesa (Paybill, Daraja
consumer key and secret), then **M-Pesa > Test Daraja Keys** and **Register URLs with Safaricom**. The callback URLs
carry a secret token.

## Backups and restore (`backups.py`)

Every live company's site is backed up nightly at **Backups > Hour** (database and files), kept on this server by the
daily / weekly / monthly rules (7 / 4 / 6) and copied to S3-compatible storage when a destination is set (Backblaze B2,
Wasabi, AWS S3, Cloudflare R2, DigitalOcean Spaces; **Test Destination** checks it). **Backups** on a company lists,
downloads, pins and restores them. A restore needs the site name typed, takes a pinned safety backup first, runs with
the site in maintenance mode, migrates, and emails the company. Admins are alerted when a company has had no backup
for 26 hours or an off-server copy fails.

**Open Site** on a company shows where its site answers, its database, apps, properties, units and tenants, last
backup and login, and runs Back Up, Migrate, Clear Cache or Reset Password in a background worker (one at a time per
site, each kept as a **SaaS Site Operation**).

## Running many companies (`service.py`)

- **Update All Companies** (Control Settings > Service, or the companies list) migrates every live site, one at a
  time; with **Update after a code change** on, this happens by itself when the Stemic Realty code on the server changes.
- The companies list: tick companies, then **Back Up**, **Update**, **Clear Cache** or **Tell About Maintenance**.
- Every 15 minutes each live site is pinged; admins are alerted when one stops answering (two checks in a row) and
  when it is back, and when the disk runs low. HTTPS certificates are checked daily (alert 14 days before expiry).
- **Service Health** shows all of it on one screen.

## Deleting a company (`deletion.py`)

**Actions > Delete Company** (typed `DELETE <slug>`): the company is suspended now and deleted after 7 days, unless
someone presses **Cancel Deletion**. Then one final backup is kept for 90 days (off-server when set up), and the
site, database, backups, domains, invoices, payments, messages and the company record are removed. A **SaaS Deletion**
record keeps what was removed and by whom. Admins are reminded the day before.

## The public demo (`demo.py`)

**Control Settings > Service > Public Demo**: Create Demo Company registers `demo.<platform domain>` (the address is
otherwise reserved) as an internal company and builds its site. Sign in, set it up with sample properties, units,
tenants and leases and a demo login, back it up, then **Save as Baseline**. Every night at the reset hour the demo is
restored from that baseline, with no safety backup and no email.

## Go-live checklist (Control Settings > Setup Check)

Platform domain; Administrator password and two-factor sign-in for platform admins; provisioning (environment, bench,
apps, database account); secrets held outside `site_config.json`; workers and scheduler; plans, invoice details and
M-Pesa; outgoing email and the sender domain's SPF and DMARC records; invoices matching payments; nightly and
off-server backups; an outside uptime check; and the demo. Each item says what to do when it is not ready.

## Before the first real company: a full run on the server

`scripts/e2e_onboarding.py` builds a real company site and checks the whole life of a company: register, approve,
pay, build (ERPNext and Property Management), log in, suspend and resume, back up / change / restore, and delete
(final copy kept). Run it on the production bench once everything is set up; it removes what it made.

```bash
cd ~/frappe-bench/sites
../env/bin/python ../apps/pos_control/scripts/e2e_onboarding.py admin.stemicrealty.com
```

In the desk, companies, invoices, payments, messages and backups are shown under plain names (a `translations/en.csv`
maps the DocType names), and **Add Company** opens the onboarding wizard rather than a blank record.

## Custom domains

A company can also be reached at its own domain (e.g. `tenants.greenhillproperties.co.ke`): **Claim a Domain** on the
company, the company publishes the TXT record, **Verify DNS**, then the server picks it up (`pm-domains-sync`, no
hand-edited nginx), the domain is checked live (a random file fetched over https from the company's site) and becomes
Active; **Make Primary** moves the company's links and emails to it. One-time server setup: `server/README.md`.

## Alerts and health

Failed or refused builds, domains going live, and invoices that disagree with their payments are alerted to every
platform admin in the bell (and by email, with a default outgoing Email Account). The Control Center page lists what
needs attention, starting with "Background jobs not running" when the workers or scheduler are down.
`scripts/watchdog.py` checks the same from the system's cron (see its header) and emails the admins directly.

## Installation on the admin bench

The admin site can share a bench with the company sites (the local provisioner needs that). From the bench folder:

```bash
bench get-app property_management https://github.com/Nyarunda/Property-Management --branch version-16
ln -s "$PWD/apps/property_management/platform/pos_control" apps/pos_control
./env/bin/pip install -e apps/pos_control
sed -i -e '$a\' sites/apps.txt   # make sure the last line ends with a line break
grep -qx pos_control sites/apps.txt || echo pos_control >> sites/apps.txt
bench new-site admin.<platform domain> --install-app pos_control
bench --site admin.<platform domain> migrate
```

Then: create a plan (Billing > Plans), fill in Control Settings (Platform Domains, branding, payment instructions),
set the provisioner keys above, and make sure the workers and scheduler run (`bench setup production <user>`).

## Secrets (production)

The MariaDB password that creates company databases should not sit in `site_config.json` in production (every bench
command and every backup can read it):

1. A file only the bench's user can read: `sudo install -d -m 700 -o <user> /etc/property-control` and
   `sudo install -m 600 -o <user> /dev/null /etc/property-control/secrets.env`, containing
   `POS_DB_ROOT_USERNAME=pos_provisioner` and `POS_DB_ROOT_PASSWORD=<its password>`.
2. Load it into the bench's processes (supervisor `environment=`, or systemd `EnvironmentFile=`). The environment wins
   over `site_config.json` (`pos_control.config.secret`).
3. A limited database account instead of root: `scripts/provisioner_account.sql` creates `pos_provisioner`, which can
   create and drop only `pos_...` databases and their logins.

## Tests

`bench --site <admin site> run-tests --app pos_control` (on a test admin site with `allow_tests`), and the
end-to-end run that builds and drops a real company site: `scripts/e2e_onboarding.py` (see its header). CI runs both
(`.github/workflows/ci.yml`, job *Control Center*).

## Not here yet

From Stemic Schools' Control Center, to port as separate pull requests when needed: agents and commission; licence
keys and per-module plans (needs a licence check in Property Management); posting the platform's own invoices to
ERPNext and KRA eTIMS (needed once you are VAT-registered); credit notes; growth KPIs and expenses.
