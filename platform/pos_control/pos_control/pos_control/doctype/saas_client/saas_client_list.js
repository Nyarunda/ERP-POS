const CLIENT_COLORS = { Draft: "gray", "Pending Approval": "yellow", Approved: "cyan", Rejected: "red", Pending: "orange", Provisioning: "blue", Active: "green", Suspended: "red", Failed: "red" };

frappe.listview_settings["SaaS Client"] = {
    add_fields: ["status", "company_name"],
    get_indicator(doc) {
        return [__(doc.status), CLIENT_COLORS[doc.status] || "gray", "status,=," + doc.status];
    },
    // "Add Shop" opens the onboarding wizard (one form for the whole journey), not a blank record
    primary_action() {
        pos_control.onboard_shop();
    }
};
