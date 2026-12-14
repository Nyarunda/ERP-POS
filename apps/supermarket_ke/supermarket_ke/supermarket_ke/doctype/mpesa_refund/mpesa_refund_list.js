frappe.listview_settings["Mpesa Refund"] = {
	get_indicator(doc) {
		return {
			Pending: [__("Pending"), "orange", "status,=,Pending"],
			Refunded: [__("Refunded"), "green", "status,=,Refunded"],
			Cancelled: [__("Cancelled"), "gray", "status,=,Cancelled"],
		}[doc.status];
	},
};
