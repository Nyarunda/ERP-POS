frappe.ui.form.on("Mpesa Callback Log", {
	refresh(frm) {
		const colors = { Received: "blue", Processed: "green", Failed: "red", Ignored: "gray" };
		frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
		if (["Received", "Failed"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Retry Now"), () =>
				frappe
					.call({ method: "supermarket_ke.supermarket_ke.doctype.mpesa_callback_log.mpesa_callback_log.retry", args: { name: frm.doc.name }, freeze: true })
					.then(() => frm.reload_doc())
			);
		}
	},
});
