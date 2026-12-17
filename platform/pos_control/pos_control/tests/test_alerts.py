"""Platform admins are told (bell notification, emailed by Frappe) when something needs them.
bench --site <site> run-tests --module pos_control.tests.test_alerts"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_bench_path, nowdate

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from pos_control import alerts, api, onboarding, provisioner
from pos_control.tests.helpers import make_eligible, remove_company

CONF = {"pos_platform_domain": "platform.test", "pos_local_provisioner": 1, "pos_db_root_password": "root-secret-123",
        "pos_site_domain": "localhost", "pos_provision_environment": "development",
        "pos_provision_allowed_benches": [get_bench_path()]}


class TestAlerts(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._enqueue = patch.object(provisioner, "enqueue")
        self._enqueue.start()
        self.admin = f"ops-{frappe.generate_hash(length=6)}@alerts.test"
        frappe.get_doc({"doctype": "User", "email": self.admin, "first_name": "Ops", "send_welcome_email": 0,
                        "roles": [{"role": "Platform Admin"}]}).insert(ignore_permissions=True)
        self.slug = "alrt-" + frappe.generate_hash(length=6).lower()
        api.register_client("Alert Company", self.slug, "head@alerts.test")

    def tearDown(self):
        self._enqueue.stop()
        self._conf.stop()
        remove_company(self.slug)  # rolls back, then removes what the provisioner's commits kept
        # the provisioner commits, so the test admin and their notifications would outlive the test
        frappe.db.delete("Notification Log", {"for_user": self.admin})
        frappe.db.delete("Has Role", {"parent": self.admin})
        frappe.db.delete("User", {"name": self.admin})
        frappe.db.commit()

    def alerts_for(self, doctype, name):
        return frappe.get_all("Notification Log", filters={"for_user": self.admin, "document_type": doctype, "document_name": name},
                              fields=["title", "type"])

    def test_a_refused_build_alerts_the_admins(self):
        sub = make_eligible(self.slug)
        job = api.queue_provisioning(self.slug, "alrt-" + frappe.generate_hash(length=12))
        onboarding.revoke_billing_exception(sub)
        with patch.object(provisioner, "_frappe_cli") as cli:
            self.assertEqual(provisioner.run(job), "refused")
        cli.assert_not_called()
        sent = self.alerts_for("SaaS Provisioning Job", job)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].title, "The site for Alert Company was refused")

    def test_a_failed_build_alerts_the_admins(self):
        make_eligible(self.slug)
        job = api.queue_provisioning(self.slug, "alrt-" + frappe.generate_hash(length=12))

        def fail(*args, **kwargs):
            if args[0] == "new-site":
                raise provisioner.ProvisioningError("new-site failed: database error")
            return ""
        with patch.object(provisioner, "_frappe_cli", side_effect=fail), patch.object(provisioner, "_site_dir_exists", return_value=False), \
                patch.object(provisioner, "_database_exists", return_value=False):
            self.assertEqual(provisioner.run(job), "Failed")
        self.assertEqual([a.title for a in self.alerts_for("SaaS Provisioning Job", job)], ["Creating the site for Alert Company failed"])

    def test_the_same_alert_is_not_repeated(self):
        for _ in range(2):
            alerts.notify_admins("Test alert", "once only", "SaaS Client", self.slug)
        self.assertEqual(len(self.alerts_for("SaaS Client", self.slug)), 1)
        self.assertIn(self.admin, alerts.platform_admins())
