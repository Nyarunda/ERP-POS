# Extending the system

## Where things live

| You want to change | Go to |
|---|---|
| Server logic, new records, reports, print formats | `apps/supermarket_ke/supermarket_ke/` (module per area: `till/`, `scale.py`, `stock.py`, `receipt.py`, `etims.py`; DocTypes, reports and print formats under `supermarket_ke/`) |
| Custom fields on ERPNext DocTypes, permissions | `apps/supermarket_ke/supermarket_ke/setup/install.py` (applied on every migrate) |
| The till screen | The POSNext patch, `posnext_mpesa/supermarket-ke-posnext.patch` (skill `posnext-patch`) |
| Scale labels in POSNext | `apps/barcode_resolver` (adapter only) |
| Versions, image, sites | `docker/` |
| Tests | `supermarket_ke/tests/smoke.py` (sections), `test_scale_parser.py`, `tests/js/` |
| Demo data | `supermarket_ke/demo.py` |

## Money rules

- Sales, payments and returns are ERPNext documents; never write ledger entries yourself.
- An M-Pesa amount on a sale must be backed by received `Mpesa Till Payment` receipts; each receipt is used once.
- Refunds are `Mpesa Refund` records an accountant closes; nothing sends money automatically.
- Stock comes from ERPNext; never keep a second copy.
- Fix a submitted document by cancelling or returning it.

## A feature from start to finish

1. Branch `feature/<slug>`; copy `specs/features/_template/` to `specs/features/<slug>/`; write requirements, plan
   and acceptance; add it to `specs/roadmap.md` as *In progress*.
2. Build slice by slice. Server first (`supermarket_ke`), then the smallest possible patch to POSNext.
3. Add smoke-test checks for every server rule; check the screen in a browser as the demo cashier.
4. Update the page in this guide and `CHANGELOG.md`.
5. Write `user-tests.json`; run `python3 scripts/new_user_test_workbook.py`.
6. Push, open the PR, wait for green CI and the owner's "merge".
