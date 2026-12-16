const CLIENT_COLORS_FORM = { Draft: "gray", "Pending Approval": "yellow", Approved: "cyan", Rejected: "red", Pending: "orange", Provisioning: "blue", Active: "green", Suspended: "red", Failed: "red" };

frappe.ui.form.on("SaaS Client", {
    onload(frm) {
        // shops are added through the onboarding wizard, which also sets up the plan, address and site
        if (frm.is_new() && pos_control.is_platform_admin()) {
            frappe.set_route("List", "SaaS Client").then(() => pos_control.onboard_shop());
        }
    },
    refresh(frm) {
        if (frm.is_new()) return;
        frm.page.set_indicator(__(frm.doc.status), CLIENT_COLORS_FORM[frm.doc.status] || "gray");
        if (frm.doc.canonical_site) frm.add_custom_button(__("Open Site"), () => open_site(frm));
        if (frm.doc.canonical_site && ["Active", "Suspended"].includes(frm.doc.status)) frm.add_custom_button(__("Apply Plan to Site"), () =>
            frappe.call({ method: "pos_control.plans.apply_now", args: { client: frm.doc.name }, freeze: true })
                .then(({ message: r }) => frappe.show_alert({ indicator: "green",
                    message: r.ske_max_tills ? __("{0}: {1} till(s) allowed", [r.ske_plan, r.ske_max_tills]) : __("{0}: no till limit", [r.ske_plan]) })), __("Actions"));
        if (frm.doc.canonical_site && frm.doc.status === "Active") frm.add_custom_button(__("Send Welcome Email"), () =>
            frappe.confirm(__("Email {0} the shop's address and a new link to set their password?", [frappe.utils.escape_html(frm.doc.admin_email || "")]), () =>
                frappe.call({ method: "pos_control.welcome.resend", args: { client: frm.doc.name }, freeze: true,
                    freeze_message: __("Sending...") }).then(({ message: r }) => {
                    frappe.show_alert({ message: __("Welcome email sent to {0}", [r.to]), indicator: "green" });
                    frm.reload_doc();
                })), __("Actions"));
        show_progress(frm);
        render_overview(frm);
        // Manual fallbacks for the automated provisioner
        if (frm.doc.status === "Pending") {
            frm.add_custom_button(__("Provision Now"), () =>
                frappe.call({ method: "pos_control.api.provision_client_now", args: { client: frm.doc.name } })
                    .then(() => provisioning_dialog(frm)), __("Actions"));
        }
        approval_actions(frm);
        if (["Approved", "Failed"].includes(frm.doc.status) && frm.doc.approved_on) {
            frm.add_custom_button(frm.doc.status === "Failed" ? __("Retry Provisioning") : __("Queue Provisioning"), () =>
                frappe.call({
                    method: "pos_control.api.queue_provisioning",
                    args: { client: frm.doc.name, request_key: `${frm.doc.name}-${Date.now()}` },
                    freeze: true,
                }).then(() => provisioning_dialog(frm)), __("Actions"));
        }
        if (["Approved", "Failed"].includes(frm.doc.status) && frm.doc.approved_on && !frm.doc.canonical_site) {
            frm.add_custom_button(__("Link Existing Site"), () => link_existing_site(frm), __("Actions"));
        }
        if (["Active", "Suspended"].includes(frm.doc.status)) {
            const next = frm.doc.status === "Active" ? "Suspended" : "Active";
            const change = (reason) => frappe.call({ method: "pos_control.api.set_client_status", freeze: true,
                args: { client: frm.doc.name, status: next, reason }, freeze_message: next === "Suspended" ? __("Suspending...") : __("Resuming...") })
                .then(() => frm.reload_doc());
            frm.add_custom_button(next === "Suspended" ? __("Suspend") : __("Resume"), () => next === "Suspended"
                ? frappe.prompt([
                    { fieldname: "why", fieldtype: "Select", label: __("Reason shown to the shop"), default: "Unpaid subscription",
                      options: ["Unpaid subscription", "Requested by the shop", "Breach of the terms of service", "Other", "(Do not say)"].join("\n") },
                    { fieldname: "note", fieldtype: "Small Text", label: __("Note for the shop (optional)"),
                      description: __("Shown on the shop's suspended page and till, e.g. what to do to restore the service.") },
                ], ({ why, note }) => change([why === "(Do not say)" ? "" : why, note].filter(Boolean).join(". ")),
                __("Suspend {0}?", [frm.doc.company_name]), __("Suspend"))
                : frappe.confirm(__("Resume {0}? Its site and till open again at once.", [frm.doc.company_name]), () => change()), __("Actions"));
        }
        frm.add_custom_button(__("Domains"), () => frappe.set_route("List", "SaaS Domain", { client: frm.doc.name }), __("View"));
        frm.add_custom_button(__("Provisioning Jobs"), () => frappe.set_route("List", "SaaS Provisioning Job", { client: frm.doc.name }), __("View"));
        if (frm.doc.subscription) {
            frm.add_custom_button(__("Subscription"), () => frappe.set_route("Form", "SaaS Subscription", frm.doc.subscription), __("View"));
        }
    },
});

// Draft -> Pending Approval -> Approved: who may move the shop on, and why it cannot be provisioned yet
function approval_actions(frm) {
    const act = (label, method, args, message) => frm.add_custom_button(label, () =>
        frappe.call({ method: `pos_control.onboarding.${method}`, args: { client: frm.doc.name, ...args }, freeze: true })
            .then(() => { frappe.show_alert({ message, indicator: "green" }); frm.reload_doc(); }), __("Approval"));
    const ask = (label, method, field, message) => frm.add_custom_button(label, () =>
        frappe.prompt({ fieldname: field, fieldtype: "Small Text", label: field === "reason" ? __("Reason") : __("Note"),
                        reqd: field === "reason" }, (values) =>
            frappe.call({ method: `pos_control.onboarding.${method}`, args: { client: frm.doc.name, ...values }, freeze: true })
                .then(() => { frappe.show_alert({ message, indicator: "green" }); frm.reload_doc(); }), label), __("Approval"));
    if (frm.doc.status === "Draft" || (frm.doc.status === "Failed" && !frm.doc.approved_on)) {
        act(__("Submit for Approval"), "submit_for_approval", {}, __("Sent for approval"));
    }
    if (frm.doc.status === "Pending Approval") ask(__("Approve"), "approve_client", "note", __("Approved"));
    if (["Pending Approval", "Approved", "Failed"].includes(frm.doc.status)) ask(__("Reject"), "reject_client", "reason", __("Rejected"));
}

// After Provision Now / Queue / Retry: say what the provisioner is doing, and what happened or went wrong
function provisioning_dialog(frm) {
    const esc = frappe.utils.escape_html;
    const d = new frappe.ui.Dialog({ title: __("Creating the site for {0}", [frm.doc.company_name]),
                                     fields: [{ fieldname: "info", fieldtype: "HTML" }] });
    const $info = d.fields_dict.info.$wrapper;
    let timer, done = false;
    const stop = () => { clearTimeout(timer); done = true; };
    d.onhide = () => { stop(); frm.reload_doc(); };
    d.show();
    const ago = (from, now) => Math.max(0, Math.round((frappe.datetime.str_to_obj(now) - frappe.datetime.str_to_obj(from)) / 1000));
    const minutes = (s) => (s < 90 ? __("{0} s", [s]) : __("{0} min", [Math.round(s / 60)]));
    const steps = (at, bad) => [__("Queued"), __("Creating the site"), __("Done")].map((label, i) => {
        const state = i < at ? "done" : i === at ? (bad ? "bad" : at === 2 ? "done" : "now") : "todo";
        const [bg, fg] = { done: ["var(--green-500)", "#fff"], now: ["var(--blue-500)", "#fff"], bad: ["var(--red-500)", "#fff"],
                           todo: ["var(--gray-200)", "var(--gray-600)"] }[state];
        return `<div style="display:flex;align-items:center;gap:8px;flex:1;min-width:0">
            <span style="flex:none;width:22px;height:22px;border-radius:50%;background:${bg};color:${fg};font-size:11px;font-weight:600;
                         display:inline-flex;align-items:center;justify-content:center">${state === "done" ? "✓" : state === "bad" ? "!" : i + 1}</span>
            <span class="small" style="font-weight:${state === "now" || state === "bad" ? 600 : 400}">${label}</span></div>`;
    }).join("");
    const box = (tone, title, body) => `<div style="display:flex;gap:6px;margin-bottom:14px">${body.steps}</div>
        <div style="font-weight:600;color:var(--${tone}-600);margin-bottom:6px">${title}</div>${body.text || ""}`;

    const poll = () => frappe.xcall("pos_control.api.provisioning_progress", { client: frm.doc.name }, "GET").then((p) => {
        if (done) return;
        const j = p.job, more = (s) => `<div class="text-muted small" style="margin-top:6px">${s}</div>`;
        const link = j ? `<a href="/app/saas-provisioning-job/${encodeURIComponent(j.name)}">${esc(j.name)}</a>` : "";
        let html, finished = false;
        if (!j) {
            html = box("gray", __("No site job yet"), { steps: steps(0), text: more(__("Queue Provisioning creates one.")) });
            finished = true;
        } else if (j.status === "Queued") {
            const waited = ago(j.queued_on, p.now);
            // the worker already ran it (its background job ended) yet the site job is still Queued: it never started building
            const passed_over = ["finished", "failed", "stopped", "canceled"].includes(j.worker_job) && waited > 10;
            const stuck = passed_over || (waited > 60 && (p.workers === 0 || !p.local_provisioner));
            html = box(stuck ? "orange" : "blue", stuck ? __("Still waiting for the provisioner") : __("Waiting for the provisioner to pick it up"), {
                steps: steps(0), text: more(__("Job {0}, queued {1} ago.", [link, minutes(waited)]))
                    + (!p.local_provisioner ? more(__("The local provisioner is switched off (pos_local_provisioner), so an external provisioner must take this job."))
                        : passed_over ? more(__("The provisioner ran it ({0}) but did not start building. Check Error Log, then use Actions > Provision Now.", [esc(j.worker_job)]))
                            : p.workers === 0 ? more(__("No background worker is running, so nothing will pick it up. Start one: {0}", ["<code>bench start</code>"]))
                                : waited > 60 ? more(__("A worker is running but has not taken it yet; it may be busy with another job.")) : ""),
            });
        } else if (j.status === "Running") {
            html = box("blue", __("Creating the site: database, ERPNext, POSNext and the supermarket app"), {
                steps: steps(1), text: more(__("Running for {0}. This usually takes 5 to 15 minutes; you can close this and come back.", [minutes(ago(j.updated_on, p.now))]))
                    + more(__("Job {0}{1}", [link, j.environment ? ` · ${esc(j.environment)}` : ""])),
            });
        } else if (j.status === "Succeeded") {
            html = box("green", __("The site is ready"), { steps: steps(2), text: more(__("{0} is live. Open it from Open Site.", [`<b>${esc(p.site || "")}</b>`])) });
            finished = true;
            if (p.site) d.set_primary_action(__("Open Site"), () => { d.hide(); open_site(frm); });
        } else if (j.refused) {
            html = box("red", __("The provisioner refused to build it"), {
                steps: steps(0, true), text: `<ul style="margin:0;padding-left:18px">${j.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`
                    + more(__("Nothing was created. Fix the above, then use Actions > Queue Provisioning. Job {0}.", [link])),
            });
            finished = true;
        } else {
            html = box("red", __("Creating the site failed"), {
                steps: steps(1, true), text: (j.error ? `<div style="color:var(--red-600)">${esc(j.error)}</div>` : "")
                    + (j.cleanup ? more(esc(j.cleanup)) : "")
                    + more(__("The full error is on job {0}; fix it, then use Actions > Retry Provisioning.", [link])),
            });
            finished = true;
        }
        $info.html(html);
        if (finished) stop(); else timer = setTimeout(poll, 3000);
    }).catch(() => { $info.html(`<div style="color:var(--red-600)">${__("Could not read the provisioning status.")}</div>`); stop(); });
    poll();
}

// Pending / Provisioning: refresh until it settles (the overview card says what is happening)
function show_progress(frm) {
    clearTimeout(frm._pm_poll);
    if (["Pending", "Provisioning"].includes(frm.doc.status)) {
        frm._pm_poll = setTimeout(() => {
            if (frappe.get_route()[0] === "Form" && cur_frm === frm && !frm.is_dirty()) frm.reload_doc();  // nosemgrep  (reviewed: only checks the form is still the one on screen before reloading it)
        }, 15000);
    }
}

// The card at the top: where the shop is on its way to a live site, what to do next, and what it has
const STAGES = [["Draft", __("Registered")], ["Pending Approval", __("Approval")], ["Approved", __("Approved")],
                ["Provisioning", __("Site")], ["Active", __("Live")]];
const STAGE_OF = { Draft: 0, "Pending Approval": 1, Approved: 2, Rejected: 1, Pending: 3, Provisioning: 3, Failed: 3, Active: 4, Suspended: 4 };

async function render_overview(frm) {
    const $box = frm.get_field("overview_html").$wrapper;
    if (frm.is_new()) return $box.empty();
    const d = frm.doc, esc = frappe.utils.escape_html, day = (x) => (x ? frappe.datetime.str_to_user(x) : "");
    const [ready, sub, job, domains] = await Promise.all([
        ["Draft", "Pending Approval", "Approved", "Pending", "Failed"].includes(d.status)
            ? frappe.xcall("pos_control.onboarding.status", { client: d.name }, "GET").catch(() => null) : null,
        d.subscription ? frappe.db.get_value("SaaS Subscription", d.subscription, ["plan", "status", "ends_on", "billing_exception"])
            .then((r) => r.message) : null,
        frappe.db.get_list("SaaS Provisioning Job", { filters: { client: d.name }, fields: ["name", "status", "attempts", "last_error", "modified"],
                                                      order_by: "creation desc", limit: 1 }).then((r) => r[0]),
        frappe.db.get_list("SaaS Domain", { filters: { client: d.name }, fields: ["name", "status"], limit: 10 }),
    ]);
    if (frm.doc.name !== d.name) return;  // moved to another shop meanwhile
    const problems = ready ? [...ready.problems, ...(ready.environment_problem ? [ready.environment_problem] : [])] : [];

    // the next step, in one line, and its tone
    const failed_reason = job && job.status === "Failed" ? (job.last_error || "").split("\n").find((l) => l.trim()) || "" : "";
    const next = {
        Draft: [__("Send it for approval when the shop's details are checked"), "gray"],
        "Pending Approval": [__("Waiting for a platform admin to approve or reject it"), "orange"],
        Approved: problems.length ? [__("Approved, but not ready to provision yet"), "orange"] : [__("Ready: queue the site from Actions"), "green"],
        Rejected: [__("Rejected. Move it back to Draft to start again"), "red"],
        Pending: problems.length ? [__("A site job is queued, but the provisioner will refuse it"), "orange"]
            : [__("Waiting for the provisioner to pick up the site job. This page refreshes by itself"), "blue"],
        Provisioning: [__("Creating the site (database, ERPNext, POSNext and the supermarket app). Usually 5 to 15 minutes"), "blue"],
        Failed: [d.approved_on ? __("The site could not be created. Fix the cause, then Actions > Retry Provisioning")
            : __("The site could not be created, and the shop has no approval: send it for approval first"), "red"],
        Active: [d.canonical_site ? __("Live at {0}", [esc(d.primary_domain || d.canonical_site)]) : __("Live"), "green"],
        Suspended: [__("Suspended: the shop cannot use its site. Resume it from Actions"), "red"],
    }[d.status] || [esc(d.status), "gray"];

    const at = STAGE_OF[d.status] ?? 0, broken = ["Rejected", "Failed", "Suspended"].includes(d.status);
    // approval steps count as done only with a recorded approval (shops live before approvals existed excepted)
    const approved = !!d.approved_on || ["Active", "Suspended"].includes(d.status);
    const steps = STAGES.map(([, label], i) => {
        let state = i < at || (i === at && d.status === "Active") ? "done" : i === at ? (broken ? "bad" : "now") : "todo";
        if (state === "done" && (i === 1 || i === 2) && !approved) state = "todo";
        const [bg, fg] = { done: ["var(--green-500)", "#fff"], now: ["var(--blue-500)", "#fff"], bad: ["var(--red-500)", "#fff"],
                           todo: ["var(--gray-200)", "var(--gray-600)"] }[state];
        return `<div style="flex:1;min-width:0;text-align:center">
            <div style="display:flex;align-items:center">
                <span style="flex:1;height:2px;background:${i === 0 ? "transparent" : i <= at && (approved || i === 1) ? "var(--green-500)" : "var(--gray-200)"}"></span>
                <span style="flex:none;width:22px;height:22px;border-radius:50%;background:${bg};color:${fg};font-size:11px;font-weight:600;
                             display:inline-flex;align-items:center;justify-content:center">${state === "done" ? "✓" : state === "bad" ? "!" : i + 1}</span>
                <span style="flex:1;height:2px;background:${i === STAGES.length - 1 ? "transparent" : i < at && (approved || i === 0) ? "var(--green-500)" : "var(--gray-200)"}"></span>
            </div>
            <div style="margin-top:4px;font-size:11.5px;line-height:1.25;overflow-wrap:anywhere;color:${state === "todo" ? "var(--text-muted)" : "var(--text-color)"};
                 font-weight:${state === "now" || state === "bad" ? 600 : 400}">
                ${state === "bad" ? __(d.status) : label}</div>
        </div>`;
    }).join("");

    const fact = (label, value) => `<div style="min-width:0"><div class="text-muted small">${label}</div>
        <div style="font-weight:600;overflow-wrap:anywhere">${value}</div></div>`;
    const sub_text = sub ? `${esc(sub.plan)} · ${__(sub.status)}${sub.ends_on ? ` · ${__("to {0}", [day(sub.ends_on)])}` : ""}`
        + (sub.billing_exception ? ` · ${__(sub.billing_exception)}` : "") : `<span class="text-muted">${__("None yet")}</span>`;
    const live_domains = domains.filter((x) => x.status === "Active").length;
    const list = (items, tone) => `<ul style="margin:6px 0 0;padding-left:18px;color:var(--${tone}-600)">${items.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>`;

    $box.html(`
        <div style="border:1px solid var(--border-color);border-radius:var(--border-radius-md);padding:14px 16px;margin-bottom:8px">
            <div style="display:flex;gap:4px;margin-bottom:12px" aria-label="${__("Onboarding progress")}">${steps}</div>
            <div style="font-weight:600;color:var(--${next[1] === "gray" ? "text-color" : next[1] + "-600"})">${next[0]}</div>
            ${problems.length && d.status !== "Draft" ? list(problems, "orange") : ""}
            ${failed_reason && d.status === "Failed" ? `<div class="small" style="margin-top:6px;color:var(--red-600)">
                ${esc(job.name)}${job.attempts ? ` · ${__("{0} attempt(s)", [job.attempts])}` : ""}: ${esc(failed_reason.slice(0, 200))}</div>` : ""}
            ${d.status === "Rejected" && d.approval_note ? `<div class="small text-muted" style="margin-top:6px">${__("Reason")}: ${esc(d.approval_note)}</div>` : ""}
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px 20px;margin-top:14px">
                ${fact(__("Subscription"), sub_text)}
                ${fact(__("Site"), d.canonical_site ? esc(d.canonical_site) : `<span class="text-muted">${__("Not created")}</span>`)}
                ${fact(__("Domains"), domains.length ? __("{0} of {1} live", [live_domains, domains.length]) : `<span class="text-muted">${__("None claimed")}</span>`)}
            </div>
            ${d.approved_on ? `<div class="small text-muted" style="margin-top:10px">${__("Approved by {0} on {1}", [esc(d.approved_by), day(d.approved_on)])}</div>` : ""}
        </div>`);
}


// The shop's site: its address, the Administrator login, and putting its plan on the site again
function open_site(frm) {
    const esc = frappe.utils.escape_html, site = frm.doc.canonical_site;
    const url = `${/\.localhost$/.test(site) ? "http" : "https"}://${frm.doc.primary_domain || site}`;
    const d = new frappe.ui.Dialog({ title: __("{0}: site", [frm.doc.company_name]), fields: [{ fieldname: "info", fieldtype: "HTML" }] });
    const row = (label, value) => `<div style="display:flex;gap:12px;padding:6px 0;border-top:1px solid var(--border-color)">
        <div class="text-muted" style="flex:0 0 130px">${label}</div><div style="min-width:0;overflow-wrap:anywhere">${value}</div></div>`;
    d.fields_dict.info.$wrapper.html(row(__("Address"), `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(url)}</a>`)
        + row(__("The till"), `<a href="${esc(url)}/pos" target="_blank" rel="noopener">${esc(url)}/pos</a>`)
        + row(__("Database"), `<code>${esc(frm.doc.database_name || "")}</code>`)
        + row(__("Administrator"), `<code class="sc-pass">••••••••</code>`));
    d.set_primary_action(__("Open in Browser"), () => window.open(url));
    d.set_secondary_action_label(__("Show Password"));
    d.set_secondary_action(() => frappe.call({ method: "pos_control.api.site_access", args: { client: frm.doc.name } })
        .then(({ message }) => d.fields_dict.info.$wrapper.find(".sc-pass").text(message.password || __("(not stored)"))));
    d.show();
}

// An ERP-POS site already on this bench (made by hand) given to an approved shop instead of building one
function link_existing_site(frm) {
    frappe.xcall("pos_control.sites.unlinked_sites", {}, "GET").then((sites) => {
        if (!sites.length) return frappe.msgprint(__("There is no ERP-POS site on this bench that another shop is not already using."));
        frappe.prompt([{ fieldname: "site", fieldtype: "Select", label: __("Site"), options: sites, reqd: 1,
                         description: __("It must answer with supermarket_ke installed. Its Administrator password is not known here.") }],
            ({ site }) => frappe.xcall("pos_control.sites.link_existing_site", { client: frm.doc.name, site })
                .then(() => { frappe.show_alert({ message: __("{0} linked", [site]), indicator: "green" }); frm.reload_doc(); }),
            __("Link an existing site"), __("Link"));
    });
}
