# ERP-POS Control Center (`pos_control`)

A Frappe v15 app for the platform's admin site (`admin.<platform domain>`). It onboards supermarkets and builds
each one its own ERP-POS site at `<shop>.<platform domain>` on the same server: ERPNext, POSNext (patched),
`supermarket_ke` and `barcode_resolver`, with its own database.

Do **not** install it on a shop's site.

Ported from Stemic Realty's `property_control` (itself from Stemic Schools' `stemic_control`). This first release
covers onboarding, approvals, plans with till limits, provisioning, suspend / resume and HTTPS per shop. Billing,
backups, service health, deletion and a shop's own domain follow (`specs/roadmap.md`).

- User guide and technical detail: [docs/SystemGuide/ControlCenter.md](../../docs/SystemGuide/ControlCenter.md)
- Running it with Docker: the repository README, *As a service (SaaS)*
- Rules for changing it: `.claude/skills/control-center/SKILL.md`
