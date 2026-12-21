// Unit tests for the patch's per-line VAT rate (POS/src/utils/itemTax.js).
// Run:  POSNEXT_DIR=/path/to/pos_next node --test posnext_mpesa/tests/item_tax.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const dir = process.env.POSNEXT_DIR;
if (!dir) throw new Error("Set POSNEXT_DIR to a POSNext checkout with the patch applied");
const { itemTaxRate } = await import(pathToFileURL(path.join(dir, "POS/src/utils/itemTax.js")).href);

const VAT = "VAT Output 16% - DS";
const rules = [{ charge_type: "On Net Total", account_head: VAT, rate: 16 }];
const rates = { items: { BEEF: { [VAT]: 0 }, SOAP: { [VAT]: 16 } }, groups: { Produce: { [VAT]: 0 } } };

test("an exempt item has no VAT, a standard one 16%", () => {
	assert.equal(itemTaxRate({ item_code: "BEEF" }, rules, rates), 0);
	assert.equal(itemTaxRate({ item_code: "SOAP" }, rules, rates), 16);
});

test("the item group's template applies when the item has none", () => {
	assert.equal(itemTaxRate({ item_code: "TOMATO", item_group: "Produce" }, rules, rates), 0);
	assert.equal(itemTaxRate({ item_code: "BEEF", item_group: "Grocery" }, rules, rates), 0);
});

test("no template: the till's own rate; actual charges ignored", () => {
	assert.equal(itemTaxRate({ item_code: "SODA" }, rules, rates), 16);
	assert.equal(itemTaxRate({ item_code: "SODA" }, [...rules, { charge_type: "Actual", account_head: "Freight", rate: 50 }], rates), 16);
	assert.equal(itemTaxRate({ item_code: "SODA" }, rules, null), 16);
	assert.equal(itemTaxRate({ item_code: "SODA" }, [], rates), 0);
});
