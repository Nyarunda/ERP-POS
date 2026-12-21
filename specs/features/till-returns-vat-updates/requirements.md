# Weighed returns, VAT per line, updates between sales: requirements

*Branch `fix/till-returns-vat-updates`. Found in the live check on duka-demo after the 20 Dec fixes (21 Dec 2026).*

## Why

1. A 0.9 kg beef sale (KES 675) could not be returned: the return quantity only took whole numbers from 1, snapped
   0.9 back to 1 and proposed a KES 750 cash refund (the server would refuse more than was sold, so the cashier is stuck).
2. The till worked out VAT at one rate (16%) for every line. Beef and tomatoes are VAT exempt: the invoice had 0 VAT
   but the screen showed KES 93.10 on the beef. Totals and receipts were right; the Subtotal/VAT split on screen was not.
3. After a server update each till reloaded itself about a minute after opening, mid-sale, and the cart was lost.

## What

1. Return quantities take decimals up to what is left to return (0.9 of 0.9 kg; 0.4 kg of it); a fraction is never
   rounded up to 1. Plus and minus step by 1 within those limits. The refund follows the quantity (0.9 × 750 = 675).
2. The cart and the payment window show each line's VAT from its Item Tax Template (exempt 0%, zero-rated 0%,
   standard 16%; the item group's template when the item has none), as ERPNext does on the invoice.
3. A new version of the till screen is applied only when the cart is empty and no sale is saving (checked every 5
   seconds); the page then reloads by itself. Tills on the old screen switch once more the old way when this update
   arrives; after that, updates wait.

## Out of scope

- Server speed (8–11 s to save a sale on duka-demo): needs the server's CPU and disk figures (`docker stats`, `top`).
- VAT on offline receipts printed before the sale reaches the server.

## Open questions

- None.
