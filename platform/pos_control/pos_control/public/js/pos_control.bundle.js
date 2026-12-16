// Shared admin-site helpers (loaded on every desk page of the admin site only).
frappe.provide("pos_control");

// A GET call that returns the message, like frappe.xcall (whose type argument exists only from Frappe v16)
pos_control.get = (method, args = {}) => frappe.call({ method, args, type: "GET" }).then((r) => r.message);

// Shared pieces for the Plan and Subscription forms
Object.assign(pos_control, {
    hero(color, icon, title, text, extra = "") {
        return `<div class="scx-hero ${color}"><div class="scx-ic">${frappe.utils.icon(icon, "md")}</div>
            <div><h4>${title}</h4><p>${text}</p>${extra}</div></div>`;
    },
    tile(label, value, note = "", bar = null) {
        const b = bar ? `<div class="scx-bar" style="--scx-bar:var(--${bar.color}-500)"><i style="width:${bar.pct}%"></i></div>
            ${bar.from ? `<div class="scx-ends"><span>${bar.from}</span><span>${bar.to}</span></div>` : ""}` : "";
        return `<div class="scx-tile"><span>${label}</span><b>${value}</b>${b}${note ? `<small>${note}</small>` : ""}</div>`;
    },
    is_platform_admin() {
        return frappe.user.has_role(["System Manager", "Platform Admin"]);
    },
    // "KES 9,500", as on invoices and messages (Frappe's own symbol for KES is "Sh")
    money(v, currency) {
        return `${currency || frappe.boot.sysdefaults.currency || "KES"} ${format_number(v || 0, null, 0)}`;
    },
});

// Record a payment made outside the system (M-Pesa, bank) on a subscription: it becomes Active and runs on by the
// months paid for. The billing release replaces this with invoices.
pos_control.record_payment = function (subscription, price, after) {
    const d = new frappe.ui.Dialog({
        title: __("Record Payment"),
        fields: [
            { fieldname: "months", fieldtype: "Select", label: __("Months paid for"), options: "1\n3\n6\n12", default: "1", reqd: 1,
              description: price ? __("Plan price: {0} a month", [pos_control.money(price)]) : "" },
            { fieldname: "amount", fieldtype: "Currency", label: __("Amount received") },
            { fieldname: "mode", fieldtype: "Select", label: __("Paid By"), options: "M-Pesa\nBank Transfer\nCheque\nCash", default: "M-Pesa", reqd: 1 },
            { fieldname: "reference", fieldtype: "Data", label: __("Reference"), reqd: 1, description: __("M-Pesa code, bank reference or cheque number") },
        ],
        primary_action_label: __("Record"),
        primary_action(v) {
            d.hide();
            frappe.call({ method: "pos_control.api.record_payment", args: { subscription, ...v }, freeze: true }).then(({ message: r }) => {
                frappe.show_alert({ indicator: "green", message: __("Recorded. Paid until {0}.", [frappe.datetime.str_to_user(r.ends_on)]) }, 8);
                after && after(r);
            });
        },
    });
    d.show();
};

// Onboard a Shop: one form that registers the shop, starts its trial (or records its first payment), claims its
// address, approves it and queues its site (pos_control.wizard.onboard_company). Every step keeps its usual checks.
pos_control.onboard_shop = function (defaults = {}) {
    const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));
    pos_control.get("pos_control.wizard.options", {}).then((o) => {
        if (!o.plans.length) {
            return frappe.msgprint({ title: __("No plans yet"), indicator: "orange",
                message: __("Create at least one plan first (Plans): every shop starts on a plan."),
                primary_action: { label: __("New Plan"), action: () => frappe.new_doc("SaaS Plan") } });
        }
        const money = (v) => pos_control.money(v, o.currency);
        const state = { plan: defaults.plan || o.defaults.plan, start: o.defaults.start, when: o.defaults.when,
                        slug_touched: false, slug: null, slug_ok: false, timer: null };
        const START = [
            ["Free trial", "calendar", __("Free trial"), __("Site now, pay before the trial ends")],
            ["Paid", "check", __("Paid now"), __("Record the payment received")],
            ["Internal / Demo", "tool", __("Internal / demo"), __("No billing")],
        ];
        const WHEN = [
            ["build", __("Approve and build the site now")],
            ["approval", __("Send to another admin to approve")],
            ["draft", __("Save as a draft")],
        ];
        const d = new frappe.ui.Dialog({
            title: __("Onboard a Shop"),
            size: "large",
            fields: [
                { fieldtype: "Section Break", label: __("The shop") },
                { fieldname: "company_name", fieldtype: "Data", label: __("Shop name"), reqd: 1, default: defaults.company_name,
                  placeholder: "Mama Mboga Supermarket", onchange: () => { if (!state.slug_touched) check_slug(); } },
                { fieldname: "admin_email", fieldtype: "Data", options: "Email", label: __("Owner or manager email"), reqd: 1,
                  description: __("Gets the login and the set-password link when the site is ready.") },
                { fieldtype: "Column Break" },
                { fieldname: "slug", fieldtype: "Data", label: __("Address"), description: "&nbsp;",
                  onchange: () => { state.slug_touched = !!d.get_value("slug"); check_slug(); } },
                { fieldname: "platform_domain", fieldtype: "Select", label: __("On domain"),
                  options: (o.platform_domains || [o.platform_domain]).join("\n"), default: o.platform_domain,
                  hidden: (o.platform_domains || []).length < 2, onchange: () => check_slug() },
                { fieldname: "contact_phone", fieldtype: "Data", options: "Phone", label: __("Phone") },
                { fieldtype: "Section Break", label: __("Plan") },
                { fieldname: "plan_html", fieldtype: "HTML" },
                { fieldtype: "Section Break", label: __("How they start") },
                { fieldname: "start_html", fieldtype: "HTML" },
                { fieldtype: "Section Break" },
                { fieldname: "trial_days", fieldtype: "Int", label: __("Trial length (days)"), default: o.defaults.trial_days,
                  depends_on: "eval:doc.start === 'Free trial'", onchange: () => summary() },
                { fieldname: "months", fieldtype: "Select", label: __("Months paid for"), options: "1\n3\n6\n12",
                  default: String([1, 3, 6, 12].includes(o.defaults.months) ? o.defaults.months : 1),
                  depends_on: "eval:doc.start === 'Paid'", onchange: () => summary() },
                { fieldname: "payment_mode", fieldtype: "Select", label: __("Paid by"), options: o.pay_modes.join("\n"),
                  default: "M-Pesa", depends_on: "eval:doc.start === 'Paid'" },
                { fieldtype: "Column Break" },
                { fieldname: "payment_ref", fieldtype: "Data", label: __("Payment reference"), placeholder: "QAB12CD34E",
                  depends_on: "eval:doc.start === 'Paid'", mandatory_depends_on: "eval:doc.start === 'Paid'",
                  description: __("M-Pesa code, bank reference or cheque number.") },
                { fieldname: "amount", fieldtype: "Currency", label: __("Amount received"), depends_on: "eval:doc.start === 'Paid'",
                  description: __("Optional, for the record.") },
                { fieldname: "start", fieldtype: "Data", hidden: 1, default: state.start },
                { fieldtype: "Section Break", label: __("When I press Onboard") },
                { fieldname: "when_html", fieldtype: "HTML" },
                { fieldname: "summary_html", fieldtype: "HTML" },
            ],
            primary_action_label: __("Onboard Shop"),
            primary_action: (v) => submit(v),
        });

        function check_slug() {
            clearTimeout(state.timer);
            state.timer = setTimeout(() => {
                const typed = d.get_value("slug"), name = d.get_value("company_name");
                if (!typed && !name) return;
                pos_control.get("pos_control.wizard.check_slug", { slug: state.slug_touched ? typed : null, company_name: name,
                    domain: d.get_value("platform_domain") || o.platform_domain })
                    .then((r) => {
                        state.slug = r.slug; state.slug_ok = r.ok;
                        if (!state.slug_touched && d.get_value("slug") !== r.slug) d.fields_dict.slug.set_input(r.slug);
                        const $d = d.fields_dict.slug.$wrapper.find(".help-box");
                        $d.html(r.ok
                            ? `<span style="color:var(--green-600)">${frappe.utils.icon("check", "xs")} ${esc(r.host)}</span>`
                            : `<span style="color:var(--red-600)">${esc(r.problem)}</span>` + (r.alternative
                                ? ` · <a href="#" class="sc-alt">${__("Use {0}", [esc(r.alternative)])}</a>` : ""));
                        $d.find(".sc-alt").on("click", (e) => { e.preventDefault(); state.slug_touched = true;
                            d.fields_dict.slug.set_input(r.alternative); check_slug(); });
                        summary();
                    });
            }, 300);
        }

        function cards(field, items, current, cls = "") {
            d.fields_dict[field].$wrapper.html(`<div class="sc-choices ${cls}">${items.map(([key, icon, title, text]) =>
                `<button type="button" class="sc-choice ${key === current ? "on" : ""}" data-key="${esc(key)}">
                    ${icon ? `<span class="sc-choice-ic">${frappe.utils.icon(icon, "md")}</span>` : ""}
                    <span><b>${title}</b><small>${text}</small></span></button>`).join("")}</div>`);
        }

        function render() {
            cards("plan_html", o.plans.map((p) => [p.name, "", esc(p.name),
                `${money(p.monthly_price)} ${__("a month")}${p.max_tills ? ` · ${p.max_tills == 1 ? __("1 till") : __("{0} tills", [p.max_tills])}` : ` · ${__("unlimited tills")}`}
                 ${p.description ? `<br>${esc(p.description)}` : ""}`]), state.plan, "sc-plans");
            cards("start_html", START, state.start, "sc-three");
            cards("when_html", WHEN.map(([k, t]) => [k, "", t, ""]), state.when, "sc-three sc-slim");
            d.fields_dict.plan_html.$wrapper.find("[data-key]").on("click", function () { state.plan = this.dataset.key; render(); });
            d.fields_dict.start_html.$wrapper.find("[data-key]").on("click", function () {
                state.start = this.dataset.key; d.set_value("start", state.start); render(); });
            d.fields_dict.when_html.$wrapper.find("[data-key]").on("click", function () { state.when = this.dataset.key; render(); });
            summary();
        }

        function summary() {
            const plan = o.plans.find((p) => p.name === state.plan) || {};
            const dom = d.get_value("platform_domain") || o.platform_domain;
            const host = state.slug ? `${state.slug}.${dom}` : `<${__("address")}>.${dom}`;
            const steps = [__("Register the shop and reserve {0}", [`<b>${esc(host)}</b>`])];
            if (state.start === "Free trial") steps.push(__("Start a {0}-day free trial of {1}", [cint(d.get_value("trial_days")) || 14, esc(plan.name || "")]));
            else if (state.start === "Paid") {
                const m = cint(d.get_value("months")) || 1;
                steps.push(__("Record the payment for {0} month(s) of {1} ({2})", [m, esc(plan.name || ""), money((plan.monthly_price || 0) * m)]));
            } else steps.push(__("Give it {0} as an internal / demo shop, with no billing", [esc(plan.name || "")]));
            if (state.when !== "draft") steps.push(__("Send it for approval"));
            const warn = [];
            if (state.when === "build") {
                steps.push(__("Approve it and build its site with ERPNext and the till (5 to 15 minutes, in the background)"));
                steps.push(__("When the site is ready, email the owner the login link"));
                if (o.environment_problem) warn.push(__("This server may not build sites yet ({0}), so the shop will be approved but its site not queued.", [esc(o.environment_problem)]));
            }
            if (state.start === "Free trial") steps.push(__("Before the trial ends, record the payment on its subscription"));
            d.fields_dict.summary_html.$wrapper.html(`<div class="sc-preview" style="margin-top:6px">
                <div style="font-weight:600;margin-bottom:4px">${__("What will happen")}</div>
                <ol>${steps.map((s) => `<li>${s}</li>`).join("")}</ol>
                ${warn.map((w) => `<div style="color:var(--orange-600);font-size:13px;margin-top:8px">${w}</div>`).join("")}</div>`);
        }

        function submit(v) {
            if (!state.slug_ok) return frappe.msgprint(__("Choose a free address for the shop first."));
            d.get_primary_btn().prop("disabled", true);
            frappe.call({ method: "pos_control.wizard.onboard_company", freeze: true, freeze_message: __("Onboarding {0}...", [esc(v.company_name)]),
                args: { ...v, slug: state.slug, plan: state.plan, start: state.start, when: state.when } })
                .then(({ message: r }) => { d.hide(); done(r); })
                .always(() => d.get_primary_btn().prop("disabled", false));
        }

        function done(r) {
            const ok = `<ul class="sc-done">${r.steps.map((s) => `<li>${frappe.utils.icon("check", "xs")} ${esc(s)}</li>`).join("")}</ul>`;
            const warn = r.warnings.map((w) => `<div class="sc-warn">${esc(w)}</div>`).join("");
            const next = r.job ? __("The site is being built. The shop's page shows its progress and refreshes by itself.")
                : r.status === "Pending Approval" ? __("Another platform admin can now approve it from the shop's page.")
                : r.status === "Draft" ? __("Saved as a draft. Send it for approval from the shop's page when ready.")
                : __("Open the shop to finish.");
            const dd = new frappe.ui.Dialog({ title: __("{0} is onboarded", [esc(d.get_value("company_name"))]),
                fields: [{ fieldname: "info", fieldtype: "HTML" }],
                primary_action_label: __("Open Shop"), primary_action: () => { dd.hide(); frappe.set_route("Form", "SaaS Client", r.client); } });
            dd.fields_dict.info.$wrapper.html(`${ok}${warn}<p style="margin:12px 0 0">${next}</p>`);
            dd.set_secondary_action_label(__("Onboard another"));
            dd.set_secondary_action(() => { dd.hide(); pos_control.onboard_shop(); });
            dd.show();
            pos_control.trigger_refresh && pos_control.trigger_refresh();
        }

        d.show();
        render();
        if (defaults.company_name) check_slug();
    });
};
