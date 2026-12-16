---
name: feature-spec
description: Use before building any feature or change in ERP-POS. Writes requirements, plan, acceptance and user test scripts in specs/features/<slug>/ and updates the roadmap.
---

# Specifying a feature

Step 1 of the feature loop in `AGENTS.md`. The spec is files in the repo, not the chat.

## Before writing

1. Read `specs/brief.md`, `specs/tech-design.md`, `specs/roadmap.md` and the module page in `docs/SystemGuide/`.
2. Read the code the feature touches: load `pos-data-model` for sales, money, stock and tax; `posnext-patch` for
   anything on the till screen.
3. Look at the real screen (POSNext as the demo cashier) before deciding what changes.
4. Ask the owner only questions whose answer changes what gets built, at most a few, each with a default.

## Files (copy `specs/features/_template/`)

- `requirements.md`: why (problem, who, cost), numbered testable requirements in plain language, out of scope, open
  questions with defaults. A small fix may stop here.
- `plan.md`: design (standard ERPNext / POSNext first, which module it extends), a change table (DocTypes and
  fields, `supermarket_ke` modules, POSNext patch files, settings with defaults and a patch for existing sites, smoke
  test sections, docs), ordered slices that each build and test on their own, risks (money, M-Pesa, VAT, eTIMS,
  POSNext upgrade risk, migration).
- `acceptance.md`: Given / When / Then rows. Each row names the smoke-test check or unit test that proves it, or the
  user test script that checks it by hand (anything only visible on the till screen).
- `user-tests.json` (step 5, after building): one script per user scenario covering every acceptance row and manual
  check. Fields: `id`, `title`, `who` (role), `where` (screen or menu), `prepare` (data), `steps` (numbered, plain
  words, button names as on screen), `expected`, `covers` (acceptance rows). No code, no field names, no URLs with
  record IDs. Then run `python3 scripts/new_user_test_workbook.py`.

## Roadmap

Add the feature to `specs/roadmap.md` as **In progress** with its spec folder; when merged, move it to **Done** with
the PR number and what is left to check by hand.

## Writing

Plain English, short sentences, Kenyan context (KES, M-Pesa, KRA). Say what the cashier or manager sees, not how the
code does it.
