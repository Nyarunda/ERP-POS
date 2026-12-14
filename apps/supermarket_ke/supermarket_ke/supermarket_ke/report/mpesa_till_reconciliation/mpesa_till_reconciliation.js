frappe.query_reports["M-Pesa Till Reconciliation"] = {
	filters: [
		{ fieldname: "mpesa_till", label: __("Till"), fieldtype: "Link", options: "Mpesa Till" },
		{
			fieldname: "from_datetime",
			label: __("From"),
			fieldtype: "Datetime",
			default: frappe.datetime.get_today() + " 00:00:00",
			reqd: 1,
		},
		{ fieldname: "to_datetime", label: __("To"), fieldtype: "Datetime", default: frappe.datetime.now_datetime(), reqd: 1 },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nUnclaimed\nClaimed\nIgnored" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data) {
			const color = { Unclaimed: "orange", Claimed: "green", Ignored: "gray" }[data.status];
			if (color) value = `<span class="indicator-pill ${color}">${value}</span>`;
		}
		return value;
	},
};
