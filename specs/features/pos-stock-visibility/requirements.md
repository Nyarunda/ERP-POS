# Stock at the till: requirements

*Branch `feature/pos-stock-visibility`. What and why; no code here.*

## Why

Cashiers can't tell what is left on the shelf or in the store from the POSNext item list, so they promise goods
that aren't there and nobody notices low stock until a shelf is empty. The owner asked for cashiers to see the
remaining stock on the items screen.

What POSNext does today:
- It shows a small number badge only on stock items.
- It rounds down: 0.735 kg shows as **0** and is coloured "out of stock"; 12.5 kg shows as 12.
- It shows no unit next to the number.
- It calls anything at 10 or below "low", whether that's 10 bottles or 10 kg, ignoring the reorder levels the shop
  set in ERPNext.
- The demo items aren't stock items at all, so the demo shows no stock.

## What

1. Every stock item in the POSNext item list (grid and list views) shows its remaining quantity in the till's
   warehouse, with the stock unit, as a line under the price: for example **24 Nos left**, **0.735 Kg left**,
   **Out of stock**. Non-stock items show no stock line.
2. Quantities are not rounded: whole numbers show without decimals; others show up to 3 decimals, trailing zeros
   dropped (0.735, 12.5).
3. The corner badge shows the same quantity, unrounded.
4. Colours: red when 0 or less ("Out of stock"; below 0 says "Negative stock"), amber when at or below the item's low
   level ("Low"), green otherwise.
5. An item's low level is its ERPNext **reorder level** for the till's warehouse (Item > Auto Re-order). Items
   without one use **Low Stock Level** in *Supermarket POS Settings* (default 10).
6. Stock updates as items go into the cart and after each sale on the till and on other tills, as POSNext does
   today. Low levels load when the till opens (and are remembered for offline use).
9. The demo's till uses the *Stores* warehouse (it used the first warehouse found, *Goods In Transit*).
7. A cashier with only the POSNext Cashier role sees all of this; no extra permissions beyond reading stock and
   reorder levels for the till's own warehouse.
8. The demo data has stock items with opening stock (a whole-unit item, a weighed item, one low and one out of
   stock), so the feature shows on a demo site. The existing demo items (tomatoes, mince, soda) stay non-stock, so
   scale labels can still be sold on a demo with no stock.

## Out of scope

- Hiding stock from cashiers, or a per-role switch.
- Stock in other warehouses on the card (POSNext's long-press "other warehouses" dialog stays as it is).
- Reorder suggestions or purchase orders (roadmap #15).
- Changing how POSNext refreshes stock.

## Open questions

- Should cashiers see exact quantities, or only In stock / Low / Out? *Default: exact quantities, as asked.*
- Default low level when an item has no reorder level? *Default: 10, the same as POSNext today, changeable in
  Supermarket POS Settings.*
