# End-of-Day report prints without QZ Tray: requirements

*Branch `fix/eod-print-without-qz`. A small fix: requirements only.*

## Why

On 20 Dec, after closing a shift on duka-demo, **Print EOD Report** showed "EOD report did not print. Please check QZ
Tray and retry." every time. POSNext prints the End-of-Day report only through QZ Tray (silent printing), which most
shops do not install. Receipts already fall back to the browser's print dialog; the EOD report did not.

## What

1. Without QZ Tray, closing a shift and tapping **Print EOD Report** opens the report with the browser's print dialog.
   With QZ Tray connected it still prints silently; if that fails, the browser dialog is used.
2. If the browser blocks the pop-up, the message says so ("allow pop-ups for this site"), not "check QZ Tray".
3. The report shows times as `2026-12-20 21:48`, not `21:48:10.089699`, so they do not wrap on an 80 mm receipt.

## Out of scope

- Printing the report automatically with no click when QZ Tray is absent (browsers block pop-ups that a click did not
  open; the first automatic attempt may be blocked, then the button works).
- Reprinting from the till after its window is closed (managers reprint from **POS Closing Shift** in the desk).

## Checked by

User test 1 in `user-tests.json`; the patch applies and the screen builds in CI.
