frappe.listview_settings["SaaS Plan"] = {
    add_fields: ["enabled"],
    get_indicator(doc) {
        return doc.enabled ? [__("Enabled"), "green", "enabled,=,1"] : [__("Disabled"), "gray", "enabled,=,0"];
    },
    formatters: {
        max_tills: (value) => (cint(value) ? value : __("No limit")),
    },
};
