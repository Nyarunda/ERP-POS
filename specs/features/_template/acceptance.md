# <Feature name>: acceptance

Each line becomes a smoke-test check (`smoke.py` section) or unit test (`test_<x>.py::<test>`) or, if it can only be checked by hand, a script in
`user-tests.json`.

| # | Given | When | Then | Checked by |
|---|---|---|---|---|
| 1 | <state> | <action> | <result> | `test_...` |
| 2 | | | | user test 1 |
