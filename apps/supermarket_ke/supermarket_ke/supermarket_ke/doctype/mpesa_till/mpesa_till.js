frappe.ui.form.on("Mpesa Till", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Test Connection"), () =>
			frm.call("test_connection").then((r) => r.message && frappe.show_alert({ message: r.message, indicator: "green" }))
		);
		frm.add_custom_button(__("Register C2B URLs"), () =>
			frappe.confirm(
				__("Register this site's confirmation and validation URLs with Safaricom for short code {0}?", [
					frm.doc.business_shortcode,
				]),
				() =>
					frm.call("register_c2b_urls").then((r) =>
						frappe.msgprint({
							title: __("Safaricom response"),
							message: `<pre>${frappe.utils.escape_html(JSON.stringify(r.message, null, 2))}</pre>`,
						})
					)
			)
		);
		frm.add_custom_button(
			__("Regenerate Callback Token"),
			() =>
				frappe.confirm(
					__("Old callback addresses stop working immediately. You must Register C2B URLs again. Continue?"),
					() => frm.call("regenerate_callback_token").then((r) => {
						frm.reload_doc();
						frappe.msgprint(r.message);
					})
				),
			__("Security")
		);
		if (frm.doc.environment === "Sandbox") {
			frm.add_custom_button(__("Simulate Payment (Sandbox)"), () =>
				frappe.prompt(
					{ fieldname: "amount", label: __("Amount (KES)"), fieldtype: "Int", default: 10, reqd: 1 },
					(v) =>
						frm.call("simulate_payment", { amount: v.amount }).then((r) =>
							frappe.msgprint({
								title: __("Safaricom sandbox response"),
								message: `<pre>${frappe.utils.escape_html(JSON.stringify(r.message, null, 2))}</pre>
								<p>${__("If accepted, the payment should appear under Mpesa Till Payment within a few seconds.")}</p>`,
							})
						),
					__("Simulate a customer payment")
				)
			);
		}
		frm.call("get_callback_urls").then((r) => {
			const urls = r.message || {};
			const rows = Object.entries(urls)
				.map(([k, v]) => `<tr><td style="width:120px"><b>${k}</b></td><td><code>${frappe.utils.escape_html(v)}</code></td></tr>`)
				.join("");
			frm.get_field("callback_urls_html").$wrapper.html(
				`<table class="table table-bordered small">${rows}</table>
				<p class="text-muted small">${__("Keep these URLs private: the token identifies this till.")}</p>`
			);
		});
	},
});
