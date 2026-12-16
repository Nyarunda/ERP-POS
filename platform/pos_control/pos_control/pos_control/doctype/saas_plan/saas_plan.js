frappe.ui.form.on("SaaS Plan", {
    refresh(frm) {
        frm.page.set_indicator(frm.doc.enabled ? __("Enabled") : __("Disabled"), frm.doc.enabled ? "green" : "gray");
        render_plan_summary(frm);
        if (!frm.is_new()) {
            frm.add_custom_button(__("Subscriptions"), () => frappe.set_route("List", "SaaS Subscription", { plan: frm.doc.name }), __("View"));
        }
    },
    monthly_price: render_plan_summary,
    max_tills: render_plan_summary,
});

function render_plan_summary(frm) {
    const $w = frm.get_field("summary_html").$wrapper;
    const limit = frm.doc.max_tills ? (frm.doc.max_tills == 1 ? __("1 till") : __("Up to {0} tills", [frm.doc.max_tills])) : __("Any number of tills");
    const tiles = (s) => `<div class="scx-row">
        ${pos_control.tile(__("Price"), pos_control.money(frm.doc.monthly_price), __("per shop, per month"))}
        ${pos_control.tile(__("Size"), limit, __("Till, stock, M-Pesa, VAT receipts"))}
        ${s ? pos_control.tile(__("Shops on this plan"), s.total,
              ["Active", "Trial", "Past Due", "Grace", "Suspended"].filter((k) => s.by_status[k]).map((k) => `${s.by_status[k]} ${__(k)}`).join(" · ") || __("None yet")) : ""}
        ${s ? pos_control.tile(__("Monthly revenue"), pos_control.money(s.mrr), __("from Active subscriptions")) : ""}
    </div>`;
    const disabled = !frm.is_new() && !frm.doc.enabled
        ? pos_control.hero("gray", "eye-off", __("Disabled"), __("New subscriptions cannot pick this plan. Shops already on it keep it until they move to another plan.")) : "";
    if (frm.is_new()) return $w.html(`<div class="scx">${tiles(null)}</div>`);
    frappe.call({ method: "pos_control.api.plan_summary", args: { plan: frm.doc.name }, type: "GET" })
        .then(({ message: s }) => $w.html(`<div class="scx">${disabled}${tiles(s)}</div>`));
}
