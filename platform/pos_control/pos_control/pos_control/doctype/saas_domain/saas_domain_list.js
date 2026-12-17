const DOMAIN_COLORS = { "Pending Verification": "orange", Verified: "blue", Active: "green", Disabled: "gray" };

frappe.listview_settings["SaaS Domain"] = {
    add_fields: ["status"],
    get_indicator(doc) {
        return [__(doc.status), DOMAIN_COLORS[doc.status] || "gray", "status,=," + doc.status];
    },
};
