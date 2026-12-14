// Minimal stubs to exercise the POS patches outside a browser
const assert = require("assert");
const calls = [];
global.window = global;
global.__ = (s, a) => (a ? s.replace(/\{(\d)\}/g, (_, i) => a[i]) : s);
global.flt = (v, p) => { v = parseFloat(v) || 0; return p === undefined ? v : Math.round(v * 10 ** p) / 10 ** p; };
global.cint = (v) => parseInt(v) || 0;
global.format_number = (v) => String(v);
global.format_currency = (v) => "KES " + v;
let cssAdded = false;
const jq = () => ({ appendTo() { cssAdded = true; }, val() {}, toggle() {}, isEmptyObject: () => false });
global.$ = Object.assign((x) => jq(x), { isEmptyObject: (o) => !o || Object.keys(o).length === 0 });
global.document = { getElementById: () => null };
let server = {};
global.frappe = {
  call(opts) { calls.push(opts); const res = server[opts.method]; if (res instanceof Error) return opts.error && opts.error(); setImmediate(() => opts.callback && opts.callback({ message: typeof res === "function" ? res(opts.args) : res })); },
  show_alert() {}, utils: { play_sound() {}, escape_html: (s) => s, debounce: (f) => f },
  dom: { freeze() {}, unfreeze() {} },
  model: { set_value: async (dt, dn, f, v) => { rows.find((r) => r.name === dn)[f] = v; } },
  realtime: { on() {}, off() {} },
};
const rows = [];
class Controller {
  constructor() { this.pos_profile = "Till 1"; this.allow_negative_stock = 1; this.frm = { doc: { items: rows, pos_profile: "Till 1", selling_price_list: "Standard Selling" } }; }
  async on_cart_update(args) { this.orig_calls = (this.orig_calls || 0) + 1; this.last_args = args;
    if (args.value === "+1") return; rows.push({ name: "row" + rows.length, item_code: args.item.item_code, qty: args.value, uom: args.item.uom, price_list_rate: flt(args.item.rate) }); }
  get_item_from_frm(item) { return rows.find((r) => r.item_code === item.item_code && r.uom === item.uom && r.price_list_rate === flt(item.rate)) || {}; }
  update_cart_html() { this.updated = (this.updated || 0) + 1; }
}
class ItemSelector {
  constructor(ctrl) { this.pos_profile = "Till 1"; this.search_field = { $input: [{}] }; this.events = { get_frm: () => ctrl.frm, item_selected: (a) => ctrl.on_cart_update(a) }; }
  set_search_value(v) { this.set_calls = (this.set_calls || []).concat([v]); }
  filter_items(o) { this.filter_calls = (this.filter_calls || []).concat([o.search_term]); }
}
class Payment {} ; Payment.prototype.render_payment_mode_dom = function () {};
class Summary {} ; Summary.prototype.print_receipt = function () { this.printed = (this.printed || 0) + 1; };

server["supermarket_ke.till.pos.get_pos_bootstrap"] = { scale: { enabled: 1, rules: [{ prefix: "21", total_length: 13 }, { prefix: "22", total_length: 13 }] }, etims: { wait: 1, wait_seconds: 3 }, till: null };
server["supermarket_ke.scale.resolve_scale_barcode"] = (a) => a.barcode.startsWith("21")
  ? { matched: true, plain: false, item_code: "TOMATO", item_name: "Tomatoes", qty: 0.735, uom: "Kg", stock_uom: "Kg", rate: 120 }
  : { matched: true, plain: true, item_code: "SODA", item_name: "Soda", uom: "Nos", stock_uom: "Nos", rate: 60 };

const ctrl = new Controller();
ctrl.item_selector = new ItemSelector(ctrl); ctrl.payment = new Payment(); ctrl.order_summary = new Summary();
global.cur_pos = ctrl;
require(require("path").join(__dirname, "..", "..", "public", "js", "pos_supermarket_ke.js"));
const tick = (ms = 30) => new Promise((r) => setTimeout(r, ms));

(async () => {
  await tick(300);
  assert.ok(Controller.prototype.__ske_patched, "patched");
  const sel = ctrl.item_selector;
  // normal product code passes through untouched
  sel.set_search_value("5901234123457");
  assert.deepStrictEqual(sel.set_calls, ["5901234123457"]);
  // first weighed scan: new line with 0.735 kg
  sel.set_search_value("2100123007352");
  await tick();
  assert.deepStrictEqual(sel.set_calls.slice(-1), [""], "search cleared");
  assert.strictEqual(rows.length, 1); assert.strictEqual(rows[0].qty, 0.735);
  // echo of the same scan through filter_items is ignored
  sel.filter_items({ search_term: "2100123007352" }); await tick();
  assert.strictEqual(rows.length, 1); assert.strictEqual(rows[0].qty, 0.735);
  assert.ok(!sel.filter_calls, "orig filter not called for scale code");
  // second scan later: weight is added to same line
  await tick(750);
  sel.set_search_value("2100123007352"); await tick();
  assert.strictEqual(rows.length, 1); assert.strictEqual(rows[0].qty, 1.47);
  // non-scale searches still reach the original filter
  sel.filter_items({ search_term: "sugar" });
  assert.deepStrictEqual(sel.filter_calls, ["sugar"]);
  // in-store 22-prefix code that is a real Item Barcode → treated as +1
  sel.set_search_value("2200000000001"); await tick();
  assert.strictEqual(ctrl.last_args.value, "+1");
  // eTIMS wait: prints once after submitted
  let n = 0; server["supermarket_ke.etims.etims_status"] = () => ({ applicable: 1, submitted: ++n >= 2 ? 1 : 0 });
  const s = ctrl.order_summary; s.doc = { doctype: "Sales Invoice", name: "SINV-1", docstatus: 1 };
  s.print_receipt(); await tick(1300);
  assert.strictEqual(s.printed, 1); assert.strictEqual(n, 2);
  // POS Invoice prints immediately
  s.doc = { doctype: "POS Invoice", name: "P-1", docstatus: 1 }; s.print_receipt();
  assert.strictEqual(s.printed, 2);
  console.log("ALL JS HARNESS TESTS PASSED");
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
