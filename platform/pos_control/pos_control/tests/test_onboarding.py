"""Who may get a company site: approval, commercial eligibility and the provisioning environment, denied by default.
bench --site <site> run-tests --module pos_control.tests.test_onboarding"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_bench_path, nowdate

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from pos_control import api, onboarding, provisioner
from pos_control.tests.helpers import approve, make_eligible, remove_company, subscription

LISTED = "frappe     15.130.1 version-15\nerpnext    15.129.0 version-15\npos_next 1.16.0 version-15\nsupermarket_ke 0.1.0 main\nbarcode_resolver 0.0.1 main\n"
CONF = {"pos_platform_domain": "platform.test", "pos_local_provisioner": 1, "pos_db_root_password": "root-secret-123",
        "pos_site_domain": "localhost", "pos_provision_environment": "development",
        "pos_provision_allowed_benches": [get_bench_path()]}


class TestOnboarding(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._enqueue = patch.object(provisioner, "enqueue")
        self._enqueue.start()
        self.slug = "onb-" + frappe.generate_hash(length=6).lower()
        api.register_client("Onboarding Company", self.slug, "head@onboarding.test")

    def tearDown(self):
        self._enqueue.stop()
        self._conf.stop()
        frappe.set_user("Administrator")
        remove_company(self.slug)

    def queue(self):
        return api.queue_provisioning(self.slug, "onb-" + frappe.generate_hash(length=12))

    def build(self, job):
        """Run the provisioner with the CLI mocked; returns its result and the commands it would have run."""
        calls = []

        def fake(*args, **kwargs):
            calls.append(args)
            return LISTED if "list-apps" in args else ""
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False), \
                patch.object(provisioner, "_database_exists", return_value=False):
            return provisioner.run(job), calls

    def operator(self, role):
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
        user = f"{role.split()[-1].lower()}-{frappe.generate_hash(length=6)}@onboarding.test"
        frappe.get_doc({"doctype": "User", "email": user, "first_name": role, "send_welcome_email": 0,
                        "roles": [{"role": role}]}).insert(ignore_permissions=True)
        return user

    # ------------------------------------------------------------------ approval
    def test_a_new_company_cannot_be_queued_until_approved(self):
        sub = subscription(self.slug)
        onboarding.grant_billing_exception(sub, onboarding.INTERNAL, "Internal test company")
        self.assertRaises(frappe.ValidationError, self.queue)  # Draft
        onboarding.submit_for_approval(self.slug)
        self.assertRaises(frappe.ValidationError, self.queue)  # Pending Approval
        onboarding.approve_client(self.slug, "Documents checked")
        client = frappe.get_doc("SaaS Client", self.slug)
        self.assertEqual((client.status, client.approved_by), ("Approved", "Administrator"))
        self.assertTrue(self.queue())

    def test_rejected_company_is_never_provisioned(self):
        make_eligible(self.slug)
        self.assertRaises(frappe.ValidationError, onboarding.reject_client, self.slug, "no")  # a reason is required
        onboarding.reject_client(self.slug, "Not a registered company")
        client = frappe.get_doc("SaaS Client", self.slug)
        self.assertEqual((client.status, client.approved_by, client.approval_note), ("Rejected", None, "Not a registered company"))
        self.assertRaises(frappe.ValidationError, self.queue)
        self.assertRaises(frappe.ValidationError, onboarding.submit_for_approval, self.slug)
        # back to Draft is the only way on, and then it needs approving again
        client.status = "Draft"
        client.save()
        self.assertRaises(frappe.ValidationError, self.queue)

    def test_a_company_with_a_queued_job_cannot_be_rejected(self):
        make_eligible(self.slug)
        self.queue()
        self.assertRaises(frappe.ValidationError, onboarding.reject_client, self.slug, "Changed our minds")

    def test_only_platform_admins_approve_or_grant_exceptions(self):
        onboarding.submit_for_approval(self.slug)
        sub = subscription(self.slug, status="Trial")
        for user in (self.operator("Control Test Bystander"), "Guest"):
            frappe.set_user(user)
            self.assertRaises(frappe.PermissionError, onboarding.approve_client, self.slug, "Looks fine")
            self.assertRaises(frappe.PermissionError, onboarding.grant_billing_exception, sub, onboarding.FREE_TRIAL, "Trial please")
        frappe.set_user(self.operator("Platform Admin"))
        onboarding.approve_client(self.slug, "Looks fine")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Approved")

    def test_approvals_cannot_be_written_directly(self):
        client = frappe.get_doc("SaaS Client", self.slug)
        client.approved_by, client.approved_on = "Administrator", frappe.utils.now_datetime()
        self.assertRaises(frappe.PermissionError, client.save)
        sub = frappe.get_doc("SaaS Subscription", subscription(self.slug))
        sub.billing_exception, sub.exception_approved_on = onboarding.INTERNAL, frappe.utils.now_datetime()
        self.assertRaises(frappe.PermissionError, sub.save)
        self.assertRaises(frappe.PermissionError, frappe.get_doc({
            "doctype": "SaaS Client", "company_name": "Forged", "slug": self.slug + "x", "admin_email": "x@onboarding.test",
            "approved_by": "Administrator", "approved_on": frappe.utils.now_datetime()}).insert)

    # ------------------------------------------------------------------ commercial eligibility
    def test_unpaid_subscription_is_not_enough(self):
        approve(self.slug)
        self.assertRaises(frappe.ValidationError, self.queue)  # no subscription at all
        sub = subscription(self.slug)
        self.assertRaises(frappe.ValidationError, self.queue)  # a Trial nobody approved
        frappe.db.set_value("SaaS Subscription", sub, "status", "Active")  # e.g. activated by hand, nothing paid
        self.assertRaises(frappe.ValidationError, self.queue)
        self.assertRaises(frappe.ValidationError, api.record_payment, sub, "", 1)  # a payment needs its reference
        api.record_payment(sub, "QON" + frappe.generate_hash(length=7).upper(), 1)
        self.assertEqual(onboarding.commercial_basis(self.slug), "Paid subscription")
        self.assertTrue(self.queue())

    def test_approved_free_trial_may_be_provisioned_until_it_ends(self):
        approve(self.slug)
        sub = subscription(self.slug, status="Trial")
        self.assertRaises(frappe.ValidationError, onboarding.grant_billing_exception, sub, onboarding.FREE_TRIAL, "short")
        onboarding.grant_billing_exception(sub, onboarding.FREE_TRIAL, "Two-week pilot for the county")
        self.assertEqual(onboarding.commercial_basis(self.slug), onboarding.FREE_TRIAL)
        frappe.db.set_value("SaaS Subscription", sub, "ends_on", add_days(nowdate(), -1))
        self.assertIsNone(onboarding.commercial_basis(self.slug))  # an ended trial no longer counts
        self.assertRaises(frappe.ValidationError, self.queue)

    def test_a_free_trial_needs_a_trial_subscription(self):
        sub = subscription(self.slug)
        frappe.db.set_value("SaaS Subscription", sub, "status", "Past Due")
        self.assertRaises(frappe.ValidationError, onboarding.grant_billing_exception, sub, onboarding.FREE_TRIAL, "Pilot company")
        self.assertRaises(frappe.ValidationError, onboarding.grant_billing_exception, sub, "Free Forever", "Pilot company")

    def test_revoking_an_exception_stops_a_queued_build(self):
        sub = make_eligible(self.slug)
        job = self.queue()
        onboarding.revoke_billing_exception(sub)
        result, calls = self.build(job)
        self.assertEqual(result, "refused")
        self.assertEqual(calls, [])  # nothing was built
        row = frappe.db.get_value("SaaS Provisioning Job", job, ["status", "last_error"], as_dict=True)
        self.assertEqual(row.status, "Failed")
        self.assertIn("No paid subscription", row.last_error)
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Approved")  # can be fixed and queued again

    # ------------------------------------------------------------------ environment
    def test_provisioner_refuses_an_unauthorised_environment(self):
        make_eligible(self.slug)
        for conf, expect in (({"pos_provision_environment": None}, "pos_provision_environment"),
                             ({"pos_provision_environment": "laptop"}, "pos_provision_environment"),
                             ({"pos_provision_allowed_benches": ["/srv/other-bench"]}, "pos_provision_allowed_benches"),
                             ({"pos_provision_environment": "production"}, ".localhost")):
            job = self.queue()
            with patch.dict(frappe.local.conf, conf):
                result, calls = self.build(job)
            self.assertEqual((result, calls), ("refused", []), conf)
            self.assertIn(expect, frappe.db.get_value("SaaS Provisioning Job", job, "last_error"))
            self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Approved")

    def test_the_environment_comes_from_site_config_only(self):
        make_eligible(self.slug)
        job = self.queue()
        # the bench can be set on the Control Settings screen; it must still be one site_config allows
        with patch.dict(frappe.local.conf, {"pos_bench_path": "/srv/other-bench"}):
            self.assertIn("pos_provision_allowed_benches", onboarding.environment_problem())
        self.assertNotIn("environment", frappe.get_meta("SaaS Client").get_valid_columns())
        result, _calls = self.build(job)
        self.assertEqual(result, "Succeeded")
        self.assertEqual(frappe.db.get_value("SaaS Provisioning Job", job, "environment"), "development")

    def test_an_eligible_company_is_built(self):
        make_eligible(self.slug)
        result, calls = self.build(self.queue())
        self.assertEqual(result, "Succeeded")
        self.assertEqual([c[0] for c in calls if c[0] == "new-site"], ["new-site"])
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Active")

    # ------------------------------------------------------------------ what the provisioning dialog is told
    def test_provisioning_progress_says_what_happened(self):
        self.assertIsNone(api.provisioning_progress(self.slug)["job"])  # nothing queued yet
        sub = make_eligible(self.slug)
        job = self.queue()
        p = api.provisioning_progress(self.slug)
        self.assertEqual((p["job"]["name"], p["job"]["status"], p["job"]["refused"]), (job, "Queued", False))
        self.assertIn("workers", p)

        onboarding.revoke_billing_exception(sub)
        self.build(job)  # refused: no longer eligible
        p = api.provisioning_progress(self.slug)["job"]
        self.assertTrue(p["refused"])
        self.assertIn("No paid subscription, running free trial or approved internal subscription", p["reasons"])

        frappe.db.set_value("SaaS Provisioning Job", job, "last_error",
                            "Traceback (most recent call last):\n  File \"x.py\", line 1\nProvisioningError: new-site failed: database error")
        p = api.provisioning_progress(self.slug)["job"]
        self.assertFalse(p["refused"])
        self.assertEqual(p["error"], "ProvisioningError: new-site failed: database error")  # not the traceback header

        frappe.set_user("Guest")
        self.assertRaises(frappe.PermissionError, api.provisioning_progress, self.slug)
