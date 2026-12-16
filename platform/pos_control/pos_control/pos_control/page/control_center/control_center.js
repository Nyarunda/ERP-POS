// Control Center: the admin site's front page. How many shops are where, and what needs a platform admin now.
frappe.pages["control-center"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Control Center"), single_column: true });
    page.set_primary_action(__("Onboard a Shop"), () => pos_control.onboard_shop(), "add");
    page.add_menu_item(__("Control Settings"), () => frappe.set_route("Form", "Control Settings"));
    const root = document.createElement("div");
    root.className = "pm-overview";
    wrapper.querySelector(".layout-main-section").appendChild(root);
    const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));
    const go = (doctype, filters) => { frappe.route_options = { ...(filters || {}) }; frappe.set_route("List", doctype); };

    const COUNTS = [
        ["companies", __("Shops"), "SaaS Client", {}],
        ["active", __("Live"), "SaaS Client", { status: "Active" }],
        ["onboarding", __("Being onboarded"), "SaaS Client", { status: ["in", ["Draft", "Pending Approval", "Approved", "Pending", "Provisioning"]] }],
        ["trials", __("On free trial"), "SaaS Subscription", { status: "Trial" }],
        ["paying", __("Paying"), "SaaS Subscription", { status: "Active" }],
        ["suspended", __("Suspended"), "SaaS Client", { status: "Suspended" }],
        ["failed", __("Site failed"), "SaaS Client", { status: "Failed" }],
    ];

    function load() {
        Promise.all([
            frappe.xcall("pos_control.api.overview", {}, "GET"),
            frappe.xcall("pos_control.api.operations_queue", { per_group: 4 }, "GET"),
        ]).then(([o, q]) => {
            const counts = COUNTS.map(([key, label], i) =>
                `<button type="button" class="pm-count" data-i="${i}"><span>${label}</span><b>${o[key]}</b></button>`).join("");
            const groups = q.groups.filter((g) => g.count);
            const attention = groups.length ? `<div class="pm-attention-grid">${groups.map((g) => `
                <div class="pm-attention-group ${g.severity}">
                    <div class="pm-attention-head"><b>${esc(__(g.label))}</b>
                        <a href="#" data-all="${esc(g.key)}">${__("View all {0}", [g.count])}</a></div>
                    ${g.items.map((it) => `<button type="button" class="pm-attention-item" data-doctype="${esc(it.doctype)}" data-name="${esc(it.name)}">
                        <strong>${esc(it.company)}</strong><span>${esc(it.detail)}</span>
                        <small>${frappe.datetime.comment_when(it.modified, true)}</small></button>`).join("")}
                </div>`).join("")}</div>`
                : `<div class="pm-attention-clear">${__("Nothing needs you right now.")}</div>`;
            root.innerHTML = `
                <p class="text-muted" style="margin:0 0 16px">${__("Shops get their own site at <b>&lt;address&gt;.{0}</b>.", [esc(o.platform_domain)])}</p>
                <div class="pm-counts">${counts}</div>
                <div class="pm-attention"><h3 class="pm-attention-title">${__("Needs attention")}</h3>${attention}</div>`;
            root.querySelectorAll("[data-i]").forEach((b) => b.addEventListener("click", () => {
                const [, , doctype, filters] = COUNTS[+b.dataset.i];
                go(doctype, filters);
            }));
            root.querySelectorAll("[data-name]").forEach((b) => b.addEventListener("click", () =>
                frappe.set_route("Form", b.dataset.doctype, b.dataset.name)));
            root.querySelectorAll("[data-all]").forEach((a) => a.addEventListener("click", (e) => {
                e.preventDefault();
                const g = q.groups.find((x) => x.key === a.dataset.all);
                if (g.doctype === "Control Settings") return frappe.set_route("Form", "Control Settings");
                go(g.doctype, g.filters);
            }));
        });
    }
    pos_control.trigger_refresh = load;
    load();
};

frappe.pages["control-center"].on_page_show = function () {
    pos_control.trigger_refresh && pos_control.trigger_refresh();
};
