#!/usr/bin/env bash
# Apply the Supermarket KE M-Pesa patch to POSNext and rebuild its screen.
# Usage: ./apply.sh /path/to/frappe-bench yoursite.co.ke
set -euo pipefail
BENCH="${1:?path to frappe-bench}"
SITE="${2:?site name}"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$BENCH/apps/pos_next"

if git apply --reverse --check "$HERE/supermarket-ke-posnext.patch" 2>/dev/null; then
	echo "Patch already applied."
else
	git apply "$HERE/supermarket-ke-posnext.patch"
	echo "Patch applied."
fi

cd POS
npm install --no-audit --no-fund
npm run build
npm run copy-html-entry
cd "$BENCH"
bench --site "$SITE" clear-website-cache
echo "Done. Reload the POS in the browser (Ctrl+Shift+R)."
