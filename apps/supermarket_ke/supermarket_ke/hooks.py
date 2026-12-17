app_name = "supermarket_ke"
app_title = "Supermarket KE"
app_publisher = "Your Company"
app_description = "Kenyan supermarket extensions for the ERPNext Point of Sale"
app_email = "admin@example.com"
app_license = "mit"
required_apps = ["erpnext"]

# Loaded on the Point of Sale page, after ERPNext's own POS code
page_js = {"point-of-sale": "public/js/pos_supermarket_ke.js"}

_invoice_events = {
	"validate": "supermarket_ke.till.invoice.validate",
	"on_submit": "supermarket_ke.till.invoice.on_submit",
	"on_cancel": "supermarket_ke.till.invoice.on_cancel",
}
doc_events = {
	"Sales Invoice": _invoice_events,
	"POS Invoice": _invoice_events,
	# a shop on the ERP-POS SaaS: no more tills than its plan allows (no limit when not set)
	"POS Profile": {"validate": "supermarket_ke.plan_limits.validate_pos_profile"},
}

# a shop the ERP-POS Control Center suspended answers "service suspended" (nothing happens when not suspended)
before_request = ["supermarket_ke.suspension.check"]

after_install = "supermarket_ke.setup.install.after_install"
after_migrate = "supermarket_ke.setup.install.after_migrate"

# Helpers available inside print formats
jinja = {"methods": ["supermarket_ke.receipt.vat_summary", "supermarket_ke.receipt.format_qty"]}

scheduler_events = {
	"hourly": ["supermarket_ke.till.pos.expire_stale_stk_requests"],
	# callbacks that failed (or were stored but not processed) are tried again: none is lost
	"cron": {"*/5 * * * *": ["supermarket_ke.till.callbacks.retry_pending"]},
}
