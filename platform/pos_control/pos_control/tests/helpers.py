"""Shared fixtures for tests that need a company the provisioner would accept (not a test module itself)."""

import frappe
from frappe.utils import add_days, nowdate

from pos_control import onboarding


def plan():
    name = "Onboarding Test Plan"
    if not frappe.db.exists("SaaS Plan", name):
        frappe.get_doc({"doctype": "SaaS Plan", "plan_name": name, "enabled": 1, "monthly_price": 1000}).insert()
    return name


def subscription(client, **values):
    return frappe.get_doc({"doctype": "SaaS Subscription", "client": client, "plan": plan(),
                           "starts_on": nowdate(), "ends_on": add_days(nowdate(), 30), **values}).insert().name


def approve(client):
    onboarding.submit_for_approval(client)
    onboarding.approve_client(client, "Checked by the test")


def make_eligible(client):
    """Approved, with an approved internal subscription: what queue_provisioning and the provisioner require."""
    approve(client)
    sub = subscription(client)
    onboarding.grant_billing_exception(sub, onboarding.INTERNAL, "Internal test company")
    return sub


def remove_company(slug):
    """provisioner.run commits, so a test's company would outlive it (and a real scheduler could act on it)."""
    frappe.db.rollback()
    subs = frappe.get_all("SaaS Subscription", filters={"client": slug}, pluck="name") or [""]
    for dt, filters in (("SaaS Provisioning Job", {"client": slug}), ("SaaS Domain", {"client": slug}),
                        ("SaaS Subscription", {"name": ("in", subs)}), ("SaaS Client", {"name": slug})):
        frappe.db.delete(dt, filters)
    frappe.db.commit()
