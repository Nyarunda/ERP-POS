// Settings fields that site_config.json can override (pos_control.config.SETTINGS)
const POS_SERVER_KEYS = {
    platform_domain: "pos_platform_domain", site_domain: "pos_site_domain", site_apps: "pos_site_apps",
    bench_path: "pos_bench_path", local_provisioner: "pos_local_provisioner",
};

frappe.ui.form.on("Control Settings", {
    refresh(frm) {
        frm.add_custom_button(__("Control Center"), () => frappe.set_route("control-center"));
        show_overrides(frm);
    },
});

// A value in the admin site's site_config.json wins over the field: say so under the field
function show_overrides(frm) {
    frappe.call({ method: "pos_control.api.platform_info", type: "GET" }).then(({ message: info }) => {
        for (const [field, key] of Object.entries(POS_SERVER_KEYS)) {
            if ((info.overrides || {})[key]) {
                frm.set_df_property(field, "description", __("Set in site_config.json ({0}): this field is ignored.", [`<code>${key}</code>`]));
            }
        }
    });
}
