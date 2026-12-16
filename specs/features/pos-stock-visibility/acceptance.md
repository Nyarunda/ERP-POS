# Stock at the till: acceptance

Each line becomes a smoke-test check (`smoke.py` section) or unit test, or, if it can only be checked by hand on the
till screen, a script in `user-tests.json`.

| # | Given | When | Then | Checked by |
|---|---|---|---|---|
| 1 | An item with a reorder level of 6 for the till's warehouse | The till asks for low stock levels | It gets 6 for that item and the default for the rest | smoke "Stock at the till" |
| 2 | Supermarket POS Settings Low Stock Level set to 4 | The till asks for low stock levels | The default is 4 | smoke "Stock at the till" |
| 3 | A user who may not sell | They ask for low stock levels | They are refused | smoke "Stock at the till" |
| 4 | A stock item with 10 in the till's warehouse | A POS sale of 3 with stock update is submitted | The warehouse shows 7 | smoke "Stock at the till" |
| 5 | Stock items with 24, 0.735 kg, 4 (reorder level 6) and 0 | The cashier opens the item list | Cards show "24 Nos left" green, "0.735 Kg left" green, "4 Nos left" amber, "Out of stock" red; badges show 24, 0.735, 4, 0 | user test 1 |
| 6 | A non-stock item | The cashier opens the item list | No stock line or badge | user test 1 |
| 7 | An item with 5 left | The cashier sells 2 | The card shows 3 left without reloading | user test 2 |
| 8 | List view | The cashier switches to list view | Same quantities and colours, unrounded | user test 1 |
| 9 | A fresh demo site | `supermarket_ke.demo.setup` runs | Stock items with opening stock exist, one low and one out of stock | smoke "Stock at the till" (demo stock present) |
