# <Feature name>: plan

## Design

<How it works, standard Frappe / ERPNext first. Which existing module it extends.>

## Changes

| Area | Item | Change |
|---|---|---|
| DocType | <Name> | <new / fields added (name, type, why)> |
| Module | `apps/supermarket_ke/supermarket_ke/<module>.py` | <procedures> |
| POSNext patch | `POS/src/<file>` | <what changes on the till screen; keep it small> |
| Settings | <Settings field> | <default, patch for existing sites> |
| Smoke test | `supermarket_ke/tests/smoke.py` | <new section or checks> |
| Unit tests | `supermarket_ke/tests/test_<x>.py` | <what they cover> |
| Docs | `docs/SystemGuide/<page>.md` | |

## Slices (build and test after each)

1. <Smallest useful piece>
2. ...

## Risks

- <Money, M-Pesa, VAT or eTIMS impact; POSNext patch size and upgrade risk; data migration.>
