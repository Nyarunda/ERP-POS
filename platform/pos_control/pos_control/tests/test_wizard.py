"""Onboard a Company (wizard.py), the company's subscription link and the Control Center's figures.
bench --site <site> run-tests --module pos_control.tests.test_wizard"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_bench_path, nowdate

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from pos_control import api, provisioner, wizard
from pos_control.tests.helpers import plan, remove_company

CONF = {"pos_platform_domain": "platform.test", "pos_site_domain": "localhost",
        "pos_provision_environment": "development", "pos_provision_allowed_benches": [get_bench_path()]}


class TestSlug(TestCase):
    def test_suggestion_drops_generic_words(self):
        self.assertEqual(wizard.suggest_slug("Mama Mboga Supermarket Ltd"), "mama-mboga")
        self.assertEqual(wizard.suggest_slug("Juma & Sons General Stores"), "juma-sons")
        self.assertEqual(wizard.suggest_slug("Tumaini Mini Market"), "tumaini")
        self.assertEqual(wizard.suggest_slug("The Supermarket"), "the-supermarket")  # only generic words: keep them
        self.assertEqual(wizard.suggest_slug("24 Hour Duka"), "s-24-hour")  # must start with a letter

    def test_reserved_and_taken(self):
        frappe.set_user("Administrator")
        self.assertFalse(wizard.check_slug("admin")["ok"])
        self.assertFalse(wizard.check_slug("A b")["ok"])
        self.assertTrue(wizard.check_slug(company_name="Brand New Wizard Rentals")["ok"])


class TestOnboardCompany(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._enqueue = patch.object(provisioner, "enqueue")
        self._enqueue.start()
        self.slug = "wiz-" + frappe.generate_hash(length=6).lower()

    def tearDown(self):
        self._enqueue.stop()
        self._conf.stop()
        remove_company(self.slug)

    def onboard(self, **kw):
        args = {"company_name": "Wizard Company", "admin_email": "manager@wizard.test", "plan": plan(), "slug": self.slug, **kw}
        return wizard.onboard_company(**args)

    def test_free_trial_built_straight_away(self):
        r = self.onboard(start="Free trial", trial_days=14, when="build")
        self.assertEqual(r["status"], "Pending")
        self.assertTrue(r["job"])
        self.assertFalse(r["warnings"])
        sub = frappe.get_doc("SaaS Subscription", r["subscription"])
        self.assertEqual((sub.status, sub.billing_exception), ("Trial", "Free Trial"))
        self.assertEqual(str(sub.ends_on), str(add_days(nowdate(), 13)))
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "subscription"), sub.name)
        self.assertEqual(frappe.db.get_value("SaaS Domain", r["host"], "status"), "Verified")
        self.assertTrue(frappe.db.get_value("SaaS Client", self.slug, "approved_on"))

    def test_paid_start_records_the_payment_and_builds(self):
        ref = "WIZ" + frappe.generate_hash(length=6).upper()
        r = self.onboard(start="Paid", months=3, amount=7500, payment_ref=ref, when="build")
        sub = frappe.db.get_value("SaaS Subscription", r["subscription"], ["status", "external_payment_ref", "ends_on"], as_dict=True)
        self.assertEqual(sub.status, "Active")
        self.assertIn(ref, sub.external_payment_ref)
        self.assertEqual(str(sub.ends_on), str(frappe.utils.add_days(frappe.utils.add_months(frappe.utils.nowdate(), 3), -1)))
        self.assertTrue(r["job"])

    def test_record_payment_extends_the_subscription(self):
        from pos_control import api

        r = self.onboard(start="Free trial", when="draft")
        out = api.record_payment(r["subscription"], "QRP" + frappe.generate_hash(length=6).upper(), 1)
        self.assertEqual(out["status"], "Active")
        again = api.record_payment(r["subscription"], "QRQ" + frappe.generate_hash(length=6).upper(), 2)
        expected = frappe.utils.add_days(frappe.utils.add_months(frappe.utils.add_days(out["ends_on"], 1), 2), -1)
        self.assertEqual(again["ends_on"], str(expected))  # runs on from the end of the paid period

    def test_paid_needs_a_reference(self):
        self.assertRaises(frappe.ValidationError, self.onboard, start="Paid")

    def test_waits_for_another_admin_or_stays_draft(self):
        self.assertEqual(self.onboard(start="Internal / Demo", when="approval")["status"], "Pending Approval")

    def test_draft(self):
        r = self.onboard(start="Internal / Demo", when="draft")
        self.assertEqual(r["status"], "Draft")
        self.assertEqual(frappe.db.get_value("SaaS Subscription", r["subscription"], "billing_exception"), "Internal / Demo")

    def test_environment_not_allowed_leaves_it_approved(self):
        with patch.dict(frappe.local.conf, {"pos_provision_environment": None}):
            r = self.onboard(start="Free trial")
        self.assertEqual(r["status"], "Approved")
        self.assertIsNone(r["job"])
        self.assertTrue(r["warnings"])

    def test_refused_step_names_itself(self):
        # acceptance 4: a refused step names itself and nothing is kept
        with self.assertRaises(frappe.ValidationError) as caught:
            self.onboard(start="Free trial", admin_email="not-an-email")
        self.assertIn("Register the shop", str(caught.exception))

    def test_own_domain_not_offered_yet(self):
        self.assertRaises(frappe.ValidationError, self.onboard, start="Free trial", custom_domain="pos.mamamboga.co.ke")

    def test_taken_address_is_refused(self):
        self.onboard(start="Internal / Demo", when="draft")
        self.assertRaises(frappe.ValidationError, self.onboard, company_name="Another", start="Internal / Demo", when="draft")

    def test_operator_only(self):
        frappe.set_user("Guest")
        try:
            self.assertRaises(frappe.PermissionError, self.onboard, start="Free trial")
        finally:
            frappe.set_user("Administrator")


class TestAfterOnboarding(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._enqueue = patch.object(provisioner, "enqueue")
        self._enqueue.start()
        self.slug = "aut-" + frappe.generate_hash(length=6).lower()
        self.r = wizard.onboard_company("Automation Company", "manager@automation.test", plan(), start="Free trial",
                                       slug=self.slug, trial_days=5, when="draft")
        self.sub = self.r["subscription"]

    def tearDown(self):
        self._enqueue.stop()
        self._conf.stop()
        remove_company(self.slug)

    def test_cancelled_subscription_is_replaced_on_the_company(self):
        new = frappe.get_doc({"doctype": "SaaS Subscription", "client": self.slug, "plan": plan(), "starts_on": nowdate()}).insert()
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "subscription"), self.sub)  # the first stays
        frappe.db.set_value("SaaS Subscription", self.sub, "status", "Cancelled")
        new.save()
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "subscription"), new.name)

    def test_control_center_figures(self):
        data = api.overview()
        self.assertGreaterEqual(data["onboarding"], 1)  # this draft company
        self.assertGreaterEqual(data["trials"], 1)
        groups = {g["key"]: g for g in api.operations_queue()["groups"]}
        self.assertEqual(list(groups)[0], "failed_sites")  # what is broken first
        self.assertIn("approval", groups)

    def test_options_use_the_onboarding_defaults(self):
        frappe.db.set_single_value("Control Settings", {"default_plan": plan(), "default_trial_days": 21,
                                                        "default_start": "Paid", "build_on_onboard": 0})
        frappe.clear_document_cache("Control Settings", "Control Settings")
        o = wizard.options()["defaults"]
        self.assertEqual((o["plan"], o["trial_days"], o["start"], o["when"]), (plan(), 21, "Paid", "approval"))
