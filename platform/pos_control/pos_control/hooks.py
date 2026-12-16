app_name = "pos_control"
app_title = "ERP-POS Control Center"
app_publisher = "Nyarunda"
app_description = "Control Center for ERP-POS: onboards supermarkets onto their own sites"
app_email = "ezranyagaka@outlook.com"
app_license = "mit"

add_to_apps_screen = [
    {
        "name": "pos_control",
        "title": "Control Center",
        "route": "/app/control-center",
        "logo": "/assets/pos_control/images/control-center.svg",
        "has_permission": "pos_control.api.has_app_permission",
    }
]

# Install only on the admin site (admin.<platform domain>), never on a shop's site.
after_install = "pos_control.setup.install"
after_migrate = "pos_control.setup.after_migrate"

# Onboard a Shop and the summary cards on forms
app_include_js = ["pos_control.bundle.js"]
app_include_css = ["pos_control.bundle.css"]

scheduler_events = {
    # the provisioner's safety net (only when switched on): hand waiting jobs to a worker, fail abandoned ones
    "cron": {"*/5 * * * *": ["pos_control.provisioner.process_queue"]},
}
