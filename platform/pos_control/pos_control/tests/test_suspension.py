"""Suspend and Resume switch the company's own site, and the status only changes when the site does.
The Frappe CLI is faked (no site is touched).
bench --site <site> run-tests --module pos_control.tests.test_suspension"""

from unittest.mock import patch

import frappe

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from pos_control import api, provisioner, sites


class TestSuspension(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, {"pos_platform_domain": "platform.test"})
        self._conf.start()
        slug = "sus-" + frappe.generate_hash(length=6).lower()
        self.client = api.register_client("Suspend Properties", slug, "head@suspend-properties.co.ke")
        self.site = f"{slug}.localhost"
        frappe.db.set_value("SaaS Client", self.client, {"status": "Active", "canonical_site": self.site})
        self.site_conf, self.calls = {}, []
        self._patches = [patch.object(provisioner, "_site_dir_exists", return_value=True),
                         patch.object(provisioner, "_frappe_cli", side_effect=self.cli),
                         patch.object(sites, "site_config", side_effect=lambda site: dict(self.site_conf))]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._conf.stop()
        frappe.db.rollback()

    def cli(self, *args, **kwargs):
        """A fake `frappe --site <site> set-config [-p] <key> <value>` that updates the fake site config."""
        self.calls.append(args)
        if "set-config" in args:
            key, value = args[-2], args[-1]
            import ast

            self.site_conf[key] = ast.literal_eval(value) if "-p" in args else value
        return ""

    def keys(self):
        return [c[-2] for c in self.calls if "set-config" in c]

    def test_suspend_blocks_the_site_and_pauses_its_jobs(self):
        api.set_client_status(self.client, "Suspended")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.client, "status"), "Suspended")
        self.assertEqual((self.site_conf["pos_suspended"], self.site_conf["pause_scheduler"]), (1, 1))
        self.assertIn("Suspend Properties", self.site_conf["pos_suspended_message"])
        self.assertEqual(self.keys()[-1], "pos_suspended")  # the block starts last, once the message is in place
        self.assertTrue(all(c[:2] == ("--site", self.site) for c in self.calls))

    def test_the_page_gets_the_reason(self):
        api.set_client_status(self.client, "Suspended", reason="Unpaid subscription")
        info = self.site_conf["pos_suspension"]
        self.assertEqual((info["company"], info["reason"]), ("Suspend Properties", "Unpaid subscription"))
        self.assertIn("email", info)  # the support address (blank until Control Settings has one)

    def test_resume_unblocks_first_then_restarts_jobs(self):
        api.set_client_status(self.client, "Suspended")
        self.calls.clear()
        api.set_client_status(self.client, "Active")
        self.assertEqual(self.keys(), ["pos_suspended", "pause_scheduler"])
        self.assertEqual((self.site_conf["pos_suspended"], self.site_conf["pause_scheduler"]), (0, 0))
        self.assertEqual(frappe.db.get_value("SaaS Client", self.client, "status"), "Active")

    def test_if_the_site_cannot_be_switched_the_status_does_not_change(self):
        def broken(*args, **kwargs):
            self.calls.append(args)
            if "pos_suspended" in args and args[-1] == "1":
                raise provisioner.ProvisioningError("set-config failed")
            return self.cli(*args)

        with patch.object(provisioner, "_frappe_cli", side_effect=broken):
            self.assertRaises(provisioner.ProvisioningError, api.set_client_status, self.client, "Suspended")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.client, "status"), "Active")
        self.assertFalse(self.site_conf.get("pos_suspended"))
        self.assertEqual(self.site_conf.get("pause_scheduler"), 0)  # put back as it was

    def test_a_site_on_another_server_is_refused(self):
        with patch.object(provisioner, "_site_dir_exists", return_value=False):
            self.assertRaises(frappe.ValidationError, api.set_client_status, self.client, "Suspended")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.client, "status"), "Active")

    def test_a_company_without_a_site_only_changes_status(self):
        frappe.db.set_value("SaaS Client", self.client, "canonical_site", None)
        api.set_client_status(self.client, "Suspended")
        self.assertEqual(self.calls, [])
        self.assertEqual(frappe.db.get_value("SaaS Client", self.client, "status"), "Suspended")

    def test_the_status_cannot_be_typed_in_by_hand(self):
        doc = frappe.get_doc("SaaS Client", self.client)
        doc.status = "Suspended"
        self.assertRaises(frappe.ValidationError, doc.save)
        self.assertEqual(self.calls, [])
