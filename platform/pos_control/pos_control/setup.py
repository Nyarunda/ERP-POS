"""Bootstrap control-plane administration without granting client access."""
import frappe

# Starting plans (editable): name, KES a month, tills
STARTING_PLANS = [("Starter", 2500, 1, "One till: a duka or mini-market"),
                  ("Business", 6000, 3, "Up to 3 tills: a supermarket"),
                  ("Chain", 15000, 10, "Up to 10 tills: a large supermarket or several branches")]


def install():
    if not frappe.db.exists("Role", "Platform Admin"):
        frappe.get_doc({"doctype": "Role", "role_name": "Platform Admin", "desk_access": 1}).insert(ignore_permissions=True)
    for name, price, tills, description in STARTING_PLANS:
        if not frappe.db.exists("SaaS Plan", name):
            frappe.get_doc({"doctype": "SaaS Plan", "plan_name": name, "enabled": 1, "monthly_price": price,
                            "max_tills": tills, "description": description}).insert(ignore_permissions=True)
    fill_new_settings_defaults()
    if not frappe.db.get_single_value("Control Settings", "default_plan") and frappe.db.exists("SaaS Plan", "Starter"):
        frappe.db.set_single_value("Control Settings", "default_plan", "Starter")


def after_migrate():
    fill_new_settings_defaults()


def fill_new_settings_defaults():
    """When an upgrade adds Control Settings fields, store their defaults once (Frappe does not, for a settings record
    that already exists). Only fields with no stored value at all are touched: the operator's choices are never
    overwritten. Without this, a new switch would read 0 (off)."""
    meta = frappe.get_meta("Control Settings")
    stored = set(frappe.db.sql_list("select field from `tabSingles` where doctype = 'Control Settings'"))
    for df in meta.fields:
        if df.default and df.fieldname not in stored and df.fieldtype not in ("Link", "Dynamic Link"):
            frappe.db.set_single_value("Control Settings", df.fieldname, df.default, update_modified=False)
    frappe.clear_document_cache("Control Settings", "Control Settings")
