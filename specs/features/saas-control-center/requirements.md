# SaaS Control Center: requirements

*Branch `feature/saas-control-center`. First release of the SaaS platform: onboarding and a site per shop. Billing,
backups and service health follow in their own PRs (roadmap).*

## Why

The owner wants to sell ERP-POS as a service: each client shop gets its own address (for example
`mamamboga.<platform domain>`) with the till, stock, M-Pesa and VAT ready, run from one server, managed from a
**Control Center** at `admin.<platform domain>`, the way Stemic Schools and Stemic Realty work. Today each shop needs
its own manual install.

## Users

- **Platform admin** (us): onboards shops, approves them, builds their sites, suspends and resumes them.
- **Shop owner** (the client): gets an email with their address and a link to set their password, then sets up the
  shop (tills, items, M-Pesa).

## What

1. **Control Center app** (`pos_control`), installed only on the admin site. Copied from Stemic Realty's
   `property_control` (same records, statuses and safeguards), changed for Frappe/ERPNext v15 and shops.
2. **Plans**: name, monthly price (KES), **number of tills** allowed, enabled. Charged per shop by plan.
3. **Onboard a Shop** (one form): shop name, contact name, email and phone, county, address (`<address>.<platform
   domain>`, checked: lower case, 3 to 49 characters, not reserved like `admin` or `www`, not taken), plan, how it
   starts (**Free trial** for N days, **Paid** with a payment reference, or **Internal / Demo**), and whether to build
   the site now, after another admin approves, or keep a draft. Every step in one go; if one is refused, nothing is
   kept and the form says why.
4. **Approval and eligibility**: a site is built only for a shop an admin approved, with a running trial, a recorded
   payment, or an internal/demo subscription, by a server allowed to build sites (setting in `site_config.json`).
5. **Site per shop**: the Control Center's worker creates `<address>.<platform domain>` on the same server with its
   own database, installs ERPNext, POSNext, `supermarket_ke` and `barcode_resolver`, checks the site answers with all
   of them, and marks the shop **Active**. A failed build is removed, the reason kept on the job, admins alerted, and
   **Retry** builds again. A build stuck for 90 minutes is failed and cleaned up.
6. **Plan limits on the shop's site**: the site knows its plan and number of tills. Adding a POS Profile (till) beyond
   the limit is refused with "Your plan allows N tills. Contact <brand> to upgrade." Changing the plan in the Control
   Center updates the site.
7. **Welcome email** to the shop's contact: the address, their user name and a set-password link. The shop's
   contact is created on the site as a System Manager with the POSNext roles.
8. **Suspend / Resume**: Suspend (with a reason) makes the shop's site answer "service suspended" on every page and
   the till, and pauses its scheduled jobs; Resume reverses it. Only takes effect when the site has changed.
9. **Addresses and HTTPS**: in production every shop address works over HTTPS without manual DNS or certificate
   steps: one wildcard DNS record (`*.<platform domain>`) and Caddy issuing a certificate on first visit, only for
   addresses the Control Center knows (admin site and Active or Suspended shops).
10. **Settings** (*Control Settings*): platform domain, brand name, support email and phone, default plan, trial days,
    how shops usually start, build straight away, apps to install. Secrets (database root password) only in the
    server's environment.
11. **Overview**: counts of shops by status, recent jobs, and the shops list with status, plan and address.
12. **Try it locally**: a Compose setting to run the Control Center on a PC with `admin.localhost` and shops at
    `<address>.localhost:8088`.

## Out of scope (later PRs, in roadmap order)

- Invoices, renewals, M-Pesa paybill for subscriptions, reminders, overdue suspension.
- Backups and restore per shop, off-server copies.
- Service health, update all shops, certificates watch.
- Deleting a shop.
- A shop's own domain (e.g. `pos.mamamboga.co.ke`).
- Self sign-up by shops from a public page.

## Open questions (defaults used)

- Platform domain: not chosen yet. *Default: a setting, `example.com` until set; production refuses to build sites
  while it is still `example.com`.*
- Plans to start with: *Default: Starter 1 till KES 2,500, Business 3 tills KES 6,000, Chain 10 tills KES 15,000 a
  month, editable.*
- Trial length: *Default 14 days.*
