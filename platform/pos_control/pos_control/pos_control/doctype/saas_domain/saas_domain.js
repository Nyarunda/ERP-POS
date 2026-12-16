const DOMAIN_COLORS_FORM = { "Pending Verification": "orange", Verified: "blue", Active: "green", Disabled: "gray" };

// A shop's address on the platform domain, claimed by Onboard a Shop. A shop's own domain comes in a later release.
frappe.ui.form.on("SaaS Domain", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.page.set_indicator(__(frm.doc.status), DOMAIN_COLORS_FORM[frm.doc.status] || "gray");
        frm.add_custom_button(__("Shop"), () => frappe.set_route("Form", "SaaS Client", frm.doc.client), __("View"));
    },
});
