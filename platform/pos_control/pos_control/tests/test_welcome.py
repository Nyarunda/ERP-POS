"""The welcome email a company's contact gets when its site is built: address, username and a set-password link, never a
password. The company's site and email sending are faked (nothing is built or sent).
bench --site <site> run-tests --module pos_control.tests.test_welcome"""

from unittest.mock import patch

import frappe
from frappe.utils import get_bench_path

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from pos_control import api, provisioner, welcome
from pos_control.tests.helpers import make_eligible, remove_company

CONF = {"pos_platform_domain": "platform.test", "pos_local_provisioner": 1, "pos_db_root_password": "root-secret-123",
        "pos_site_domain": "localhost", "pos_provision_environment": "development",
        "pos_provision_allowed_benches": [get_bench_path()]}
LISTED = "frappe     15.130.1 version-15\nerpnext    15.129.0 version-15\npos_next 1.16.0 version-15\nsupermarket_ke 0.1.0 main\nbarcode_resolver 0.0.1 main\n"
LINK = "https://wel.example/update-password?key=ONE-TIME-KEY"


class TestWelcome(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._patches = [patch.object(provisioner, "enqueue"), patch.object(provisioner, "_database_exists", return_value=False),
                         patch.object(provisioner, "_site_dir_exists", return_value=False)]
        for p in self._patches:
            p.start()
        self._mail = patch.object(frappe, "sendmail")
        self.sendmail = self._mail.start()
        self.slug = "wel-" + frappe.generate_hash(length=6).lower()
        api.register_client("Welcome Properties", self.slug, "Manager@Welcome-Properties.co.ke")
        make_eligible(self.slug)
        self.job = api.queue_provisioning(self.slug, "wel-" + frappe.generate_hash(length=12))
        self.calls = []

    def tearDown(self):
        self._mail.stop()
        for p in self._patches:
            p.stop()
        self._conf.stop()
        frappe.set_user("Administrator")
        remove_company(self.slug)

    def cli(self, company_reply=None):
        def fake(*args, **kwargs):
            self.calls.append(args)
            if "execute" in args:
                return company_reply if company_reply is not None else f'noise\n{{"user": "head@welcome.test", "link": "{LINK}", "hours": 24}}\n'
            return LISTED if "list-apps" in args else ""
        return patch.object(provisioner, "_frappe_cli", side_effect=fake)

    def test_a_built_company_is_emailed_its_address_and_a_set_password_link(self):
        with self.cli():
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        site = f"{self.slug}.localhost"
        execute = next(c for c in self.calls if "execute" in c)
        self.assertEqual(execute[:4], ("--site", site, "execute", "supermarket_ke.first_admin.create"))
        self.assertIn("Manager@Welcome-Properties.co.ke", execute[-1])
        mail = self.sendmail.call_args.kwargs
        self.assertEqual((mail["recipients"], mail["reference_name"]), (["Manager@Welcome-Properties.co.ke"], self.slug))
        self.assertIn("Welcome Properties is ready", mail["subject"])
        self.assertIn(LINK, mail["message"])
        self.assertIn(f"http://{site}", mail["message"])  # a .localhost test site is plain http
        self.assertIn(f"http://{site}/pos", mail["message"])
        self.assertIn("head@welcome.test", mail["message"])
        self.assertNotIn("root-secret-123", mail["message"])
        self.assertNotIn(api.site_access(self.slug)["password"], mail["message"])  # never the Administrator password
        self.assertTrue(frappe.db.get_value("SaaS Client", self.slug, "welcome_sent_on"))

    def test_a_failed_welcome_never_undoes_the_build_and_the_admins_are_told(self):
        with self.cli(company_reply="Traceback: something broke\n"), \
                patch("pos_control.alerts.notify_admins") as alert:
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Active")
        self.sendmail.assert_not_called()
        self.assertFalse(frappe.db.get_value("SaaS Client", self.slug, "welcome_sent_on"))
        self.assertTrue(any("welcome email" in c.args[0] for c in alert.call_args_list))
        self.assertTrue(frappe.db.exists("Error Log", {"method": f"Welcome email not sent for {self.slug}"}))

    def test_resend_gives_a_fresh_link_and_is_for_platform_admins_only(self):
        with self.cli():
            provisioner.run(self.job)
            self.sendmail.reset_mock()
            self.assertEqual(welcome.resend(self.slug)["to"], "Manager@Welcome-Properties.co.ke")
        self.assertEqual(self.sendmail.call_count, 1)
        self.assertEqual(sum("execute" in c for c in self.calls), 2)  # a new link from the company's site each time
        frappe.set_user("Guest")
        self.assertRaises(frappe.PermissionError, welcome.resend, self.slug)

    def test_no_welcome_before_the_site_is_ready(self):
        self.assertRaises(frappe.ValidationError, welcome.send, self.slug)
        self.sendmail.assert_not_called()

    def test_test_addresses_never_get_mail(self):
        frappe.db.set_value("SaaS Client", self.slug, "admin_email", "manager@welcome.test")
        with self.cli():
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        self.sendmail.assert_not_called()
        self.assertFalse(frappe.db.get_value("SaaS Client", self.slug, "welcome_sent_on"))

    def test_the_welcome_carries_the_plan(self):
        sub = frappe.db.get_value("SaaS Subscription", {"client": self.slug}, ["name", "plan"], as_dict=True)
        frappe.db.set_value("SaaS Plan", sub.plan, {"monthly_price": 9500, "max_tills": 3})
        with self.cli():
            provisioner.run(self.job)
        message = self.sendmail.call_args.kwargs["message"]
        self.assertIn(sub.plan, message)
        self.assertIn("3 tills", message)
        self.assertIn("9,500", message)  # the plan's monthly price
        self.assertIn("Set your password", message)
        self.assertIn("/pos", message)  # where the till is
