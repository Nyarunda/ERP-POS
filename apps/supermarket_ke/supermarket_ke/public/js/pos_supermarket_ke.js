// Supermarket KE – extensions for the ERPNext Point of Sale (v15 / v16)
//  * weighing-scale barcodes (weight or price embedded labels)
//  * M-Pesa till payments: pick received payments or send an STK push
//  * hold receipt printing until KRA eTIMS has signed the invoice
(() => {
	const SKE = (window.supermarket_ke = window.supermarket_ke || {});
	if (SKE.loaded) return;
	SKE.loaded = true;

	// ------------------------------------------------------------------ bootstrap
	function wait_for_pos(cb, tries = 0) {
		const pos = window.cur_pos;
		if (pos && pos.item_selector && pos.payment && pos.order_summary) return cb(pos);
		if (tries > 900) return; // give up after ~3 minutes (e.g. opening entry never made)
		setTimeout(() => wait_for_pos(cb, tries + 1), 200);
	}

	SKE.ensure_config = function (pos) {
		pos = pos || window.cur_pos;
		const profile = pos && (pos.pos_profile || (pos.frm && pos.frm.doc.pos_profile));
		if (!profile) return Promise.resolve(null);
		if (SKE.config && SKE.config_profile === profile) return Promise.resolve(SKE.config);
		if (SKE._loading && SKE._loading_profile === profile) return SKE._loading;
		SKE._loading_profile = profile;
		SKE._loading = new Promise((resolve) => {
			frappe.call({
				method: "supermarket_ke.till.pos.get_pos_bootstrap",
				args: { pos_profile: profile },
				callback: (r) => {
					SKE.config = r.message || {};
					SKE.config_profile = profile;
					SKE._loading = null;
					resolve(SKE.config);
				},
				error: () => {
					SKE._loading = null;
					resolve(null);
				},
			});
		});
		return SKE._loading;
	};

	function apply_patches(pos) {
		const C = Object.getPrototypeOf(pos);
		if (C.__ske_patched) return SKE.ensure_config(pos);
		C.__ske_patched = true;
		patch_controller(C);
		patch_selector(Object.getPrototypeOf(pos.item_selector));
		patch_payment(Object.getPrototypeOf(pos.payment));
		patch_summary(Object.getPrototypeOf(pos.order_summary));
		inject_css();
		return SKE.ensure_config(pos).then(() => {
			if (pos.payment && pos.payment.$payment_modes) add_mpesa_button(pos.payment);
		});
	}

	wait_for_pos(apply_patches);

	// ------------------------------------------------------------------ scale barcodes
	function is_scale_candidate(code) {
		const scale = SKE.config && SKE.config.scale;
		code = String(code || "").trim();
		if (!scale || !scale.enabled || !/^\d+$/.test(code)) return false;
		return (scale.rules || []).some((r) => code.length === cint(r.total_length || 13) && code.startsWith(r.prefix));
	}

	function handle_scale(selector, code) {
		const now = Date.now();
		// the same scan can reach us twice (scanner event + debounced search); ignore the echo
		if (SKE._last_scan && SKE._last_scan.code === code && now - SKE._last_scan.t < 700) return;
		SKE._last_scan = { code, t: now };

		const frm = selector.events.get_frm();
		frappe.call({
			method: "supermarket_ke.scale.resolve_scale_barcode",
			args: { barcode: code, pos_profile: selector.pos_profile, price_list: frm.doc.selling_price_list },
			callback: (r) => {
				const d = r.message || {};
				if (!d.matched) {
					frappe.show_alert({ message: __("No item found for barcode {0}", [code]), indicator: "orange" });
					frappe.utils.play_sound("error");
					return;
				}
				const item = { item_code: d.item_code, uom: d.uom, stock_uom: d.stock_uom, rate: d.rate };
				if (d.plain) {
					selector.events.item_selected({ field: "qty", value: "+1", item });
				} else {
					selector.events.item_selected({ field: "qty", value: d.qty, item, ske_scale_qty: d.qty });
					frappe.show_alert(
						{
							message: `${frappe.utils.escape_html(d.item_name)}: ${format_number(d.qty, null, 3)} ${frappe.utils.escape_html(d.uom)}`,
							indicator: "green",
						},
						3
					);
				}
				frappe.utils.play_sound("submit");
			},
			error: () => frappe.utils.play_sound("error"),
		});
	}

	function patch_selector(S) {
		const orig_set = S.set_search_value;
		const orig_filter = S.filter_items;

		// barcode scanners land here (onScan → set_search_value)
		S.set_search_value = function (value) {
			if (is_scale_candidate(value)) {
				clearTimeout(this.last_search);
				this.barcode_scanned = false;
				handle_scale(this, String(value).trim());
				return orig_set.call(this, "");
			}
			return orig_set.apply(this, arguments);
		};

		// typed / pasted codes land here after the search debounce
		S.filter_items = function (opts) {
			const term = String((opts && opts.search_term) || "").trim();
			if (term && is_scale_candidate(term)) {
				$(this.search_field.$input[0]).val("");
				this.$clear_search_btn && this.$clear_search_btn.toggle(false);
				handle_scale(this, term);
				return;
			}
			return orig_filter.apply(this, arguments);
		};
	}

	function patch_controller(C) {
		const orig = C.on_cart_update;
		C.on_cart_update = async function (args) {
			if (!args || args.ske_scale_qty === undefined) return orig.apply(this, arguments);

			const qty = flt(args.ske_scale_qty, 3);
			const row = this.get_item_from_frm(args.item);
			if ($.isEmptyObject(row)) {
				return orig.call(this, { field: "qty", value: qty, item: args.item });
			}
			// same item already in the cart: add the weight instead of replacing it
			frappe.dom.freeze();
			try {
				const new_qty = flt(flt(row.qty) + qty, 3);
				if (!this.allow_negative_stock) {
					await this.check_stock_availability(
						row,
						new_qty * (row.conversion_factor || 1),
						row.warehouse || this.frm.doc.set_warehouse
					);
				}
				await frappe.model.set_value(row.doctype, row.name, "qty", new_qty);
				this.update_cart_html(row);
			} catch (e) {
				console.error(e);
			} finally {
				frappe.dom.unfreeze();
			}
			return row;
		};
	}

	// ------------------------------------------------------------------ M-Pesa
	function patch_payment(P) {
		const orig_render = P.render_payment_mode_dom;
		P.render_payment_mode_dom = function () {
			const out = orig_render.apply(this, arguments);
			SKE.ensure_config().then(() => add_mpesa_button(this));
			return out;
		};
	}

	function add_mpesa_button(payment) {
		const cfg = SKE.config && SKE.config.till;
		if (!cfg || !payment.$payment_modes) return;
		const mode = payment.sanitize_mode_of_payment(cfg.mode_of_payment);
		const $mode = payment.$payment_modes.find(`.mode-of-payment[data-mode="${mode}"]`);
		if (!$mode.length || $mode.find(".ske-mpesa-btn").length) return;

		const frm = payment.events.get_frm();
		const codes = frm.doc.mpesa_receipts || "";
		$mode.append(
			`<div class="ske-mpesa-bar">
				<button class="btn btn-sm btn-primary ske-mpesa-btn">${__("Confirm M-Pesa")}</button>
				<span class="ske-mpesa-codes">${frappe.utils.escape_html(codes)}</span>
			</div>`
		);
		payment.$payment_modes.off("click.ske").on("click.ske", ".ske-mpesa-btn", (e) => {
			e.preventDefault();
			e.stopPropagation();
			SKE.open_mpesa_dialog(payment, cfg, mode);
		});
	}

	SKE.open_mpesa_dialog = function (payment, cfg, mode) {
		const frm = payment.events.get_frm();
		const doc = frm.doc;
		const currency = doc.currency;
		const fmt = (v) => format_currency(v, currency);
		const total = flt(doc.rounded_total || doc.grand_total);
		const other = (doc.payments || [])
			.filter((p) => p.mode_of_payment !== cfg.mode_of_payment)
			.reduce((a, p) => a + flt(p.amount), 0);
		const due = Math.max(flt(total - other - flt(doc.loyalty_amount), 2), 0);

		const selected = new Set(
			String(doc.mpesa_receipts || "")
				.split(/[\s,]+/)
				.filter(Boolean)
		);
		let rows = [];
		let auto_note = "";
		let poll = null;
		let stk_poll = null;

		const d = new frappe.ui.Dialog({
			title: __("M-Pesa · Till {0}", [cfg.till_number || cfg.name]),
			size: "large",
			fields: [
				{ fieldtype: "HTML", fieldname: "due_html" },
				{ fieldtype: "Section Break", label: __("Send STK push"), hidden: cfg.stk ? 0 : 1 },
				{ fieldtype: "Data", fieldname: "phone", label: __("Customer phone"), default: doc.contact_mobile || "" },
				{ fieldtype: "Column Break" },
				{ fieldtype: "Currency", fieldname: "stk_amount", label: __("Amount"), default: Math.ceil(due) },
				{ fieldtype: "Column Break" },
				{ fieldtype: "Button", fieldname: "send_stk", label: __("Send prompt") },
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "stk_status" },
				{ fieldtype: "Section Break", label: __("Payments received on this till") },
				{ fieldtype: "Data", fieldname: "search", label: __("Search receipt, name, phone or amount") },
				{ fieldtype: "HTML", fieldname: "list_html" },
			],
			primary_action_label: __("Use selected"),
			primary_action: () => apply(),
			secondary_action_label: __("Clear selection"),
			secondary_action: () => {
				selected.clear();
				auto_note = "";
				render();
			},
		});

		const selected_total = () =>
			flt(
				rows.filter((r) => selected.has(r.trans_id)).reduce((a, r) => a + flt(r.amount), 0),
				2
			);

		function render() {
			const sel = selected_total();
			const cls = sel && Math.abs(sel - due) < 0.01 ? "text-success" : sel ? "text-warning" : "";
			d.fields_dict.due_html.$wrapper.html(
				`<div class="ske-due">
					<div><div class="text-muted">${__("Due on M-Pesa")}</div><div class="ske-big">${fmt(due)}</div></div>
					<div><div class="text-muted">${__("Selected")}</div><div class="ske-big ${cls}">${fmt(sel)}</div></div>
				</div>${auto_note ? `<div class="ske-note">${auto_note}</div>` : ""}`
			);
			const $list = d.fields_dict.list_html.$wrapper;
			if (!rows.length) {
				$list.html(
					`<div class="ske-empty">${__("Waiting for payments… Ask the customer to pay {0} to till {1}.", [
						fmt(due),
						frappe.utils.escape_html(cfg.till_number || ""),
					])}</div>`
				);
				return;
			}
			const esc = frappe.utils.escape_html;
			const body = rows
				.map((r) => {
					const on = selected.has(r.trans_id);
					const time = r.trans_time ? moment(r.trans_time).format("HH:mm:ss") : "";
					return `<tr class="ske-row ${on ? "ske-sel" : ""}" data-id="${esc(r.trans_id)}">
						<td><input type="checkbox" ${on ? "checked" : ""}></td>
						<td>${time}</td>
						<td><b>${esc(r.trans_id)}</b>${r.source === "STK" ? ' <span class="badge">STK</span>' : ""}</td>
						<td>${esc(r.customer_name || "")}</td>
						<td class="text-muted">${esc(r.msisdn || "")}</td>
						<td class="text-right"><b>${fmt(r.amount)}</b></td>
					</tr>`;
				})
				.join("");
			$list.html(
				`<table class="table table-sm ske-table">
					<thead><tr><th></th><th>${__("Time")}</th><th>${__("Receipt")}</th><th>${__("Name")}</th><th>${__("Phone")}</th><th class="text-right">${__("Amount")}</th></tr></thead>
					<tbody>${body}</tbody>
				</table>`
			);
		}

		function load() {
			return new Promise((resolve) => {
				frappe.call({
					method: "supermarket_ke.till.pos.get_unclaimed_payments",
					args: {
						pos_profile: doc.pos_profile,
						search: d.get_value("search") || "",
						include: Array.from(selected).join(","),
					},
					callback: (r) => {
						rows = r.message || [];
						if (!selected.size && due > 0) {
							const exact = rows.filter((x) => Math.abs(flt(x.amount) - due) < 0.01);
							if (exact.length === 1) {
								selected.add(exact[0].trans_id);
								auto_note = __("Auto-selected the only payment of exactly {0}. Confirm the name with the customer.", [
									fmt(due),
								]);
							}
						}
						render();
						resolve();
					},
					error: () => resolve(),
				});
			});
		}

		function set_stk_status(indicator, message) {
			d.fields_dict.stk_status.$wrapper.html(
				message ? `<div class="alert alert-${indicator} ske-stk">${frappe.utils.escape_html(message)}</div>` : ""
			);
		}

		function watch_stk(checkout_request_id) {
			clearInterval(stk_poll);
			const started = Date.now();
			stk_poll = setInterval(() => {
				frappe.call({
					method: "supermarket_ke.till.pos.get_stk_status",
					args: { checkout_request_id },
					callback: (r) => {
						const s = r.message || {};
						if (s.status === "Success") {
							clearInterval(stk_poll);
							set_stk_status("success", __("Paid. M-Pesa receipt {0}", [s.trans_id]));
							if (s.trans_id) selected.add(s.trans_id);
							auto_note = "";
							load();
							frappe.utils.play_sound("submit");
						} else if (s.status === "Failed" || s.status === "Cancelled") {
							clearInterval(stk_poll);
							set_stk_status("danger", s.result_desc || __(s.status));
							frappe.utils.play_sound("error");
						} else if (Date.now() - started > 120000) {
							clearInterval(stk_poll);
							set_stk_status(
								"warning",
								__("No reply yet. If the customer paid, the payment will show in the list below.")
							);
						}
					},
				});
			}, 2500);
		}

		d.fields_dict.send_stk.$input.on("click", () => {
			const phone = d.get_value("phone");
			const amount = d.get_value("stk_amount");
			if (!phone) {
				frappe.show_alert({ message: __("Enter the customer's phone number"), indicator: "orange" });
				return;
			}
			set_stk_status("info", __("Sending prompt…"));
			frappe.call({
				method: "supermarket_ke.till.pos.send_stk_push",
				args: { pos_profile: doc.pos_profile, phone, amount },
				callback: (r) => {
					const m = r.message;
					set_stk_status(
						"info",
						__("Prompt sent to {0} for {1}. Waiting for the customer's PIN…", [m.phone, fmt(m.amount)])
					);
					watch_stk(m.checkout_request_id);
				},
				error: () => set_stk_status("danger", __("Could not send the prompt")),
			});
		});

		d.fields_dict.list_html.$wrapper.on("click", ".ske-row", function () {
			const id = $(this).attr("data-id");
			selected.has(id) ? selected.delete(id) : selected.add(id);
			auto_note = "";
			render();
		});
		d.fields_dict.search.$input.on("input", frappe.utils.debounce(load, 300));

		function apply() {
			const chosen = rows.filter((r) => selected.has(r.trans_id));
			const sum = flt(
				chosen.reduce((a, r) => a + flt(r.amount), 0),
				2
			);
			const codes = chosen.map((r) => r.trans_id).join(", ");
			frm.set_value("mpesa_receipts", codes);
			const control = payment[`${mode}_control`];
			if (control) {
				control.set_value(sum);
			} else {
				const p = (doc.payments || []).find((x) => x.mode_of_payment === cfg.mode_of_payment);
				if (p) frappe.model.set_value(p.doctype, p.name, "amount", sum).then(() => payment.update_totals_section(doc));
			}
			payment.$payment_modes.find(`.${mode}-amount`).html(fmt(sum));
			payment.$payment_modes.find(".ske-mpesa-codes").text(codes);
			if (sum > due + 0.01) {
				frappe.show_alert(
					{ message: __("Customer sent {0} more than due. Give the difference as change.", [fmt(sum - due)]), indicator: "orange" },
					8
				);
			}
			d.hide();
		}

		const on_payment = (data) => {
			if (data && data.till === cfg.name) load();
		};
		frappe.realtime.on("ske_till_payment", on_payment);
		poll = setInterval(load, 5000);
		d.onhide = () => {
			clearInterval(poll);
			clearInterval(stk_poll);
			frappe.realtime.off("ske_till_payment", on_payment);
		};

		render();
		d.show();
		load();
	};

	// ------------------------------------------------------------------ eTIMS-aware printing
	function patch_summary(O) {
		const orig_print = O.print_receipt;
		O.print_receipt = function () {
			const cfg = SKE.config && SKE.config.etims;
			const doc = this.doc;
			if (!cfg || !cfg.wait || !doc || doc.doctype !== "Sales Invoice" || doc.docstatus !== 1) {
				return orig_print.apply(this, arguments);
			}
			const me = this;
			const args = arguments;
			const seconds = cint(cfg.wait_seconds) || 8;
			const deadline = Date.now() + seconds * 1000;
			let printed = false;
			const print = () => {
				if (printed) return;
				printed = true;
				orig_print.apply(me, args);
			};
			frappe.show_alert({ message: __("Waiting for KRA eTIMS signature…"), indicator: "blue" }, seconds);
			const tick = () =>
				frappe.call({
					method: "supermarket_ke.etims.etims_status",
					args: { doctype: doc.doctype, name: doc.name },
					callback: (r) => {
						const s = r.message || {};
						if (!s.applicable || s.submitted) return print();
						if (Date.now() > deadline) {
							frappe.show_alert(
								{
									message: __("eTIMS has not confirmed yet. Printed without CU details; reprint later."),
									indicator: "orange",
								},
								8
							);
							return print();
						}
						setTimeout(tick, 1000);
					},
					error: print,
				});
			tick();
		};
	}

	// ------------------------------------------------------------------ styles
	function inject_css() {
		if (document.getElementById("ske-css")) return;
		const css = `
			.ske-mpesa-bar { margin-top: 6px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
			.ske-mpesa-codes { font-size: 11px; color: var(--text-muted); word-break: break-all; }
			.ske-due { display: flex; gap: 32px; margin-bottom: 4px; }
			.ske-big { font-size: 22px; font-weight: 700; }
			.ske-note { font-size: 12px; color: var(--orange-600, #c05621); margin-top: 4px; }
			.ske-empty { padding: 18px; text-align: center; color: var(--text-muted); border: 1px dashed var(--border-color); border-radius: 8px; }
			.ske-table tr.ske-row { cursor: pointer; }
			.ske-table tr.ske-sel { background: var(--green-50, #f0fff4); }
			.ske-stk { margin: 0; padding: 8px 12px; }
		`;
		$(`<style id="ske-css">${css}</style>`).appendTo("head");
	}
})();
