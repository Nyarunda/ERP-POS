# SaaS Control Center: acceptance

| # | Given | When | Then | Checked by |
|---|---|---|---|---|
| 1 | Addresses `admin`, `www`, `Ab`, `-x`, `shop_1`, `mama-mboga` | Checked | Only `mama-mboga` is accepted | `test_policy.py` |
| 2 | A shop status | Moved to another | Only the allowed moves (Draft → Pending Approval → Approved → Pending → Provisioning → Active ⇄ Suspended; Failed → Pending) pass | `test_policy.py` |
| 3 | A Free Trial ended yesterday, an unapproved shop, a Paid subscription without reference | Build requested | Refused with the reason | `test_onboarding.py`; unapproved also in `e2e.py` |
| 4 | Onboard a Shop with a step refused (address taken) | Submitted | Nothing is kept; the message names the step | `test_wizard.py` |
| 5 | A shop onboarded on Free trial, build now | The worker runs | Site `<address>.<site domain>` exists with all four apps, shop Active, job Succeeded | `e2e.py` |
| 6 | The built site | Opened | The shop's contact exists with System Manager and POSNext roles; a welcome email is queued on the admin site | `e2e.py` |
| 7 | Plan with 1 till | A second till (POS Profile) is added on the shop's site | Refused, naming the plan limit; after changing to a 3-till plan it is accepted | smoke "Plan limits (SaaS)" (refusal); `e2e.py` (plan values reach the site); user test 2 |
| 8 | An Active shop | Suspended with a reason | Its site answers 503 "service suspended" and its scheduler is paused; Resume serves it again | `e2e.py` |
| 9 | A failed build | The job fails | The half-made site and database are removed, the job holds the reason, admins alerted, Retry works | `e2e.py` (forced failure) |
| 10 | Caddy asks about `shop.<domain>`, `admin.<domain>`, `unknown.<domain>` | `tls_allowed` | 200, 200, 404 | `e2e.py` |
| 11 | Platform admin in the Control Center | Uses Onboard a Shop, Suspend, Resume, Retry | Works from the screens as described | user tests 1–3 |
| 12 | A real server with the wildcard DNS record | A new shop's address is opened | HTTPS works on first visit | user test 4 |
