const SUB_COLORS = { Trial: "blue", Active: "green", "Past Due": "orange", Grace: "orange", Suspended: "red", Cancelled: "gray" };

frappe.ui.form.on("SaaS Subscription", {
    setup(frm) {
        frm.set_query("plan", () => ({ filters: { enabled: 1 } }));
    },
    refresh(frm) {
        if (frm.is_new()) return frm.get_field("summary_html").$wrapper.empty();
        frm.page.set_indicator(__(frm.doc.status), SUB_COLORS[frm.doc.status] || "gray");
        frappe.call({ method: "pos_control.api.subscription_summary", args: { subscription: frm.doc.name }, type: "GET" })
            .then(({ message: s }) => {
                render_subscription(frm, s);
                if (pos_control.is_platform_admin()) add_actions(frm, s);
            });
        frm.add_custom_button(__("Shop"), () => frappe.set_route("Form", "SaaS Client", frm.doc.client), __("View"));
    },
});

function days_until(date) {
    return date ? frappe.datetime.get_diff(date, frappe.datetime.get_today()) : null;
}

function render_subscription(frm, s) {
    const d = frm.doc, fmt = (x) => frappe.datetime.str_to_user(x), esc = frappe.utils.escape_html;
    const left = days_until(d.ends_on);
    const company = esc(s.client.company_name || d.client);

    // What the status means and the obvious next step
    const ending = left !== null && left <= 30 && left >= 0;
    const text = {
        Trial: __("{0} is trying {1}. When the shop pays, use Record Payment: that makes it Active.", [company, esc(d.plan)]),
        Active: ending ? __("Paid, but it ends in {0} days ({1}). Record the next payment when the shop pays.", [left, fmt(d.ends_on)])
            : left !== null && left < 0 ? __("The paid period ended on {0}. Renew it or mark it Past Due.", [fmt(d.ends_on)])
                : d.ends_on ? __("Paid up until {0}. Nothing to do.", [fmt(d.ends_on)]) : __("Paid up with no end date."),
        "Past Due": __("Payment is late. The shop still works; move it to Grace or Suspended if it stays unpaid, or record its payment."),
        Grace: __("Last chance before suspension. The shop still works for now."),
        Suspended: __("Billing is suspended. To stop the shop's site too, use Suspend on the shop."),
        Cancelled: __("This subscription is closed and cannot be renewed. Start a new subscription for the shop if it returns."),
    }[d.status];
    const [color, icon] = {
        Trial: ["blue", "calendar"], Active: ending || left < 0 ? ["orange", "solid-warning"] : ["green", "check"], "Past Due": ["orange", "solid-warning"],
        Grace: ["orange", "solid-warning"], Suspended: ["red", "lock"], Cancelled: ["gray", "close"],
    }[d.status] || ["gray", "solid-info"];

    // Period progress
    let period_note = "", bar = null;
    if (d.ends_on) {
        const total = Math.max(frappe.datetime.get_diff(d.ends_on, d.starts_on), 1);
        const used = Math.min(Math.max(frappe.datetime.get_diff(frappe.datetime.get_today(), d.starts_on), 0), total);
        bar = { pct: Math.round((used / total) * 100), color: left < 0 ? "red" : left <= 30 ? "orange" : "green", from: fmt(d.starts_on), to: fmt(d.ends_on) };
    } else {
        period_note = __("Started {0}, no end date", [fmt(d.starts_on)]);
    }
    const period_value = left === null ? __("Open-ended") : left >= 0 ? __("{0} days left", [left]) : __("Ended {0} days ago", [-left]);

    const limit = s.plan.max_tills ? (s.plan.max_tills == 1 ? __("1 till") : __("{0} tills", [s.plan.max_tills])) : __("no till limit");
    frm.get_field("summary_html").$wrapper.html(`<div class="scx">
        ${pos_control.hero(color, icon, `${company}: ${__(d.status)}`, text)}
        <div class="scx-row">
            ${pos_control.tile(__("Subscription period"), period_value, period_note, bar)}
            ${pos_control.tile(__("Plan"), `${esc(d.plan)} · ${pos_control.money(s.plan.monthly_price)}<small style="display:inline">/${__("mo")}</small>`, limit)}
            ${pos_control.tile(__("Payment recorded"), d.external_payment_ref ? esc(d.external_payment_ref) : __("None yet"),
                d.billing_exception ? __(d.billing_exception) : "")}
        </div>
    </div>`);
}

// A site before payment: an operator-approved free trial or internal / demo shop (see onboarding.py)
function site_exception_actions(frm) {
    const d = frm.doc, group = __("Site Without Payment");
    const grant = (kind, label) => frm.add_custom_button(label, () =>
        frappe.prompt({ fieldname: "note", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, ({ note }) =>
            frappe.call({ method: "pos_control.onboarding.grant_billing_exception", args: { subscription: d.name, kind, note }, freeze: true })
                .then(() => { frappe.show_alert({ message: __("{0} approved", [__(kind)]), indicator: "green" }); frm.reload_doc(); }),
        label), group);
    if (d.billing_exception) {
        frm.add_custom_button(__("Revoke {0}", [__(d.billing_exception)]), () =>
            frappe.confirm(__("Revoke the {0} exception? The shop then needs a paid subscription to be provisioned.", [__(d.billing_exception)]), () =>
                frappe.call({ method: "pos_control.onboarding.revoke_billing_exception", args: { subscription: d.name } })
                    .then(() => frm.reload_doc())), group);
    } else if (!["Cancelled", "Suspended"].includes(d.status)) {
        if (d.status === "Trial") grant("Free Trial", __("Approve Free Trial"));
        grant("Internal / Demo", __("Approve as Internal / Demo"));
    }
}

function add_actions(frm, s) {
    const d = frm.doc, act = __("Actions");
    const call = (method, args, msg) => frappe.call({ method: `pos_control.api.${method}`, args, freeze: true }).then((r) => {
        frappe.show_alert({ message: msg, indicator: "green" });
        frm.reload_doc();
        return r;
    });
    site_exception_actions(frm);
    if (d.status !== "Cancelled") {
        frm.add_custom_button(__("Record Payment"), () => pos_control.record_payment(d.name, s.plan.monthly_price, () => frm.reload_doc()), __("Billing"));
    }
    for (const st of ["Past Due", "Grace", "Suspended", "Cancelled"]) {
        if (!s.next.includes(st)) continue;
        const label = { "Past Due": __("Mark Past Due"), Grace: __("Give Grace"), Suspended: __("Suspend"), Cancelled: __("Cancel Subscription") }[st];
        frm.add_custom_button(label, () => frappe.confirm(
            st === "Cancelled" ? __("Cancel this subscription for good? It cannot be renewed afterwards.") : __("Set this subscription to {0}?", [__(st)]),
            () => call("set_subscription_status", { subscription: d.name, status: st }, __("Now {0}", [__(st)]))), act);
    }
}
