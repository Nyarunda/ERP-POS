"""Platform settings: the Control Settings screen, with site_config.json taking precedence.

A value set in the admin site's site_config.json wins (deployment overrides, and how tests configure things); otherwise
the Control Settings value applies; otherwise the default. Secrets (the database root password) are
read from site_config only and never stored in, or shown by, the database.
"""

import frappe

# key -> (Control Settings field, default)
SETTINGS = {
    "pos_platform_domain": ("platform_domain", "example.com"),
    # site folders are "<address>.<site domain>"; empty = the shop's platform domain, so the folder is its address
    "pos_site_domain": ("site_domain", None),
    "pos_site_apps": ("site_apps", "erpnext\npos_next\nsupermarket_ke\nbarcode_resolver"),
    "pos_bench_path": ("bench_path", None),
    "pos_local_provisioner": ("local_provisioner", 0),
}


def _settings():
    if not frappe.db.exists("DocType", "Control Settings"):
        return None
    return frappe.get_cached_doc("Control Settings")


def get(key):
    if frappe.conf.get(key) not in (None, ""):
        return frappe.conf.get(key)
    field, default = SETTINGS[key]
    settings = _settings()
    value = settings.get(field) if settings else None
    return value if value not in (None, "") else default


def source(key) -> str:
    """Where a setting currently comes from: 'site_config', 'settings' or 'default'."""
    if frappe.conf.get(key) not in (None, ""):
        return "site_config"
    settings = _settings()
    return "settings" if settings and settings.get(SETTINGS[key][0]) not in (None, "") else "default"


# Secrets: the process environment first (in production, loaded by supervisor / systemd from a file only the bench's
# user can read, e.g. /etc/pos-control/secrets.env), then site_config.json (development). Never Control Settings.
SECRETS = {
    "pos_db_root_username": "POS_DB_ROOT_USERNAME",  # the MariaDB account that creates shop databases
    "pos_db_root_password": "POS_DB_ROOT_PASSWORD",
}


def secret(key):
    """A secret's value and where it came from: (value, 'environment' | 'site_config' | None)."""
    import os

    value = os.environ.get(SECRETS[key])
    if value:
        return value, "environment"
    value = frappe.conf.get(key)
    if key == "pos_db_root_password" and not value:
        value = frappe.conf.get("root_password")  # bench's own name for it
    return (value, "site_config") if value else (None, None)


def site_apps() -> list[str]:
    apps = get("pos_site_apps")
    if isinstance(apps, str):
        apps = [a.strip() for a in apps.replace(",", "\n").splitlines()]
    return [a for a in apps if a]
