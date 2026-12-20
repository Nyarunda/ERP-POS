// Unit tests for the patch's pure cash helpers (POS/src/utils/cashTender.js).
// Run against a POSNext checkout with the patch applied:  POSNEXT_DIR=/path/to/pos_next node --test posnext_mpesa/tests
import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const dir = process.env.POSNEXT_DIR;
if (!dir) throw new Error("Set POSNEXT_DIR to a POSNext checkout with the patch applied");
const { quickCashAmounts, isLargeOverpayment } = await import(
	pathToFileURL(path.join(dir, "POS/src/utils/cashTender.js")).href
);

test("quick cash amounts follow Kenyan notes", () => {
	assert.deepEqual(quickCashAmounts(240), [240, 300, 500, 1000]);
	assert.deepEqual(quickCashAmounts(180), [180, 200, 500, 1000]);
	assert.deepEqual(quickCashAmounts(1230), [1230, 1300, 1500, 2000]);
	assert.deepEqual(quickCashAmounts(500), [500, 600, 1000, 2000]);
	assert.deepEqual(quickCashAmounts(103.45), [104, 200, 500, 1000]);
});

test("nothing due still offers notes", () => {
	assert.deepEqual(quickCashAmounts(0), [50, 100, 500, 1000]);
});

test("the next note up is not a large overpayment", () => {
	assert.equal(isLargeOverpayment(240, 500), false);
	assert.equal(isLargeOverpayment(240, 1000), false);
	assert.equal(isLargeOverpayment(1230, 2000), false);
	assert.equal(isLargeOverpayment(240, 240), false);
});

test("a double tap or an extra zero is", () => {
	assert.equal(isLargeOverpayment(240, 2000), true);
	assert.equal(isLargeOverpayment(1230, 12300), true);
	assert.equal(isLargeOverpayment(0, 500), false);
});
