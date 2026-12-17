"""Local provisioner against a database, with Frappe's CLI mocked (no real sites are created).
bench --site <site> run-tests --module pos_control.tests.test_provisioner"""

import os
from types import SimpleNamespace
from unittest.mock import patch

import frappe

try:
    from frappe.tests import IntegrationTestCase as TestCase
except ImportError:
    from frappe.tests.utils import FrappeTestCase as TestCase

from frappe.utils import get_bench_path

from pos_control import api, provisioner
from pos_control.tests.helpers import make_eligible, remove_company

CONF = {"pos_platform_domain": "platform.test", "pos_local_provisioner": 1, "pos_db_root_password": "root-secret-123",
        "pos_site_domain": "localhost", "pos_provision_environment": "development",
        "pos_provision_allowed_benches": [get_bench_path()]}
LISTED = "frappe     15.130.1 version-15\nerpnext    15.129.0 version-15\npos_next 1.16.0 version-15\nsupermarket_ke 0.1.0 main\nbarcode_resolver 0.0.1 main\n"
WELCOME = 'warning noise\n{"user": "manager@prov.test", "link": "http://x.localhost/update-password?key=K3Y", "hours": 24}\n'


class TestProvisioner(TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self._enqueue = patch.object(provisioner, "enqueue")  # tests call run() directly
        self._enqueue.start()
        self._db = patch.object(provisioner, "_database_exists", return_value=False)  # no real MariaDB root login
        self._db.start()
        self._mail = patch.object(frappe, "sendmail")  # the welcome email: recorded, never sent
        self.sendmail = self._mail.start()
        self.slug = "prov-" + frappe.generate_hash(length=6).lower()
        api.register_client("Provisioned Company", self.slug, "manager@prov.test")
        make_eligible(self.slug)
        api.request_domain(self.slug, f"{self.slug}.platform.test")
        self.job = api.queue_provisioning(self.slug, "prov-" + frappe.generate_hash(length=12))

    def tearDown(self):
        self._mail.stop()
        self._db.stop()
        self._enqueue.stop()
        self._conf.stop()
        # provisioner.run commits, so this company would outlive the test; left Queued, a real scheduler on the same
        # site (with the local provisioner on) would later build an actual prov-* site for it
        remove_company(self.slug)

    def cli(self, fail_new_site=False):
        calls = []

        def fake(*args, **kwargs):
            calls.append(args)
            if args[0] == "new-site" and fail_new_site:
                raise provisioner.ProvisioningError("new-site failed: database error")
            if "execute" in args:  # supermarket_ke.first_admin.create on the new site
                return WELCOME
            return LISTED if "list-apps" in args else ""
        return calls, fake

    def test_does_nothing_when_switched_off(self):
        with patch.dict(frappe.local.conf, {"pos_local_provisioner": 0}):
            self.assertEqual(provisioner.run(self.job), "disabled")
        self.assertEqual(frappe.db.get_value("SaaS Provisioning Job", self.job, "status"), "Queued")

    def test_success_activates_company_and_stores_password(self):
        calls, fake = self.cli()
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False):
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        site = f"{self.slug}.localhost"
        new_site = next(c for c in calls if c[0] == "new-site")
        self.assertEqual(new_site[1], site)
        self.assertIn("supermarket_ke", new_site)
        self.assertIn("pos_next", new_site)
        database = new_site[new_site.index("--db-name") + 1]
        self.assertEqual(database, "pos_" + self.slug.replace("-", "_"))  # named after the company, not random
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "database_name"), database)
        self.assertTrue(any("list-apps" in c for c in calls))  # readiness checked before success
        self.assertEqual(frappe.db.get_value("SaaS Provisioning Job", self.job, "status"), "Succeeded")
        client = frappe.get_doc("SaaS Client", self.slug)
        self.assertEqual((client.status, client.canonical_site), ("Active", site))
        self.assertEqual(frappe.db.get_value("SaaS Domain", f"{self.slug}.platform.test", "status"), "Active")
        access = api.site_access(self.slug)
        self.assertEqual(access["site"], site)
        self.assertTrue(access["password"] and access["password"] != "*" * len(access["password"]))
        self.assertEqual(provisioner.run(self.job), "Succeeded")  # a second run does nothing

    def test_a_site_on_a_real_domain_is_told_its_https_address(self):
        calls, fake = self.cli()
        with patch.dict(frappe.local.conf, {"pos_site_domain": "platform.test"}), \
                patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False):
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        site = f"{self.slug}.platform.test"
        self.assertIn(("--site", site, "set-config", "host_name", f"https://{site}"), calls)
        self.assertLess(next(i for i, c in enumerate(calls) if "list-apps" in c),
                        next(i for i, c in enumerate(calls) if "host_name" in c))  # after the readiness check

    def test_the_new_sites_config_is_readable_by_the_bench_user_only(self):
        import tempfile

        calls, fake = self.cli()
        with tempfile.TemporaryDirectory() as folder:
            config = os.path.join(folder, "site_config.json")
            with open(config, "w") as f:
                f.write("{}")
            os.chmod(config, 0o664)
            with patch.object(provisioner, "_site_config_path", return_value=config), patch.object(provisioner, "_frappe_cli", side_effect=fake), \
                    patch.object(provisioner, "_site_dir_exists", return_value=False):
                self.assertEqual(provisioner.run(self.job), "Succeeded")
            self.assertEqual(os.stat(config).st_mode & 0o777, 0o600)

    def test_a_development_site_keeps_plain_http(self):
        calls, fake = self.cli()
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False):
            self.assertEqual(provisioner.run(self.job), "Succeeded")
        self.assertFalse(any("host_name" in c for c in calls))

    def test_failure_marks_job_and_company_failed(self):
        calls, fake = self.cli(fail_new_site=True)
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", side_effect=[False, True]):
            self.assertEqual(provisioner.run(self.job), "Failed")
        job = frappe.get_doc("SaaS Provisioning Job", self.job)
        self.assertEqual(job.status, "Failed")
        self.assertIn("database error", job.last_error)
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Failed")
        self.assertTrue(any(c[0] == "drop-site" for c in calls))  # the half-made site is cleaned up

    def test_an_existing_database_is_never_overwritten(self):
        calls, fake = self.cli()
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False), \
                patch.object(provisioner, "_database_exists", return_value=True):
            self.assertEqual(provisioner.run(self.job), "Failed")
        self.assertFalse([c for c in calls if c[0] in ("new-site", "drop-site")])  # nothing created, nothing dropped
        self.assertIn("already exists", frappe.db.get_value("SaaS Provisioning Job", self.job, "last_error"))

    def test_database_names_fit_mariadb(self):
        self.assertEqual(provisioner.database_name("ukulima-house"), "pos_ukulima_house")
        self.assertLessEqual(len(provisioner.database_name("a" + "b" * 48)), 64)

    def test_secrets_are_scrubbed_from_command_output(self):
        result = SimpleNamespace(stdout="Access denied using password root-secret-123", stderr="", returncode=1)
        frappe.flags.pos_cli_in_tests = True  # subprocess.run is mocked below; nothing real runs
        try:
            with patch("subprocess.run", return_value=result):
                with self.assertRaises(provisioner.ProvisioningError) as caught:
                    provisioner._frappe_cli("new-site", "x.localhost", secrets_=("root-secret-123",))
        finally:
            frappe.flags.pos_cli_in_tests = False
        self.assertNotIn("root-secret-123", str(caught.exception))
        self.assertIn("********", str(caught.exception))

    def test_tests_cannot_run_the_real_cli(self):
        with patch("subprocess.run") as run:
            self.assertRaises(provisioner.ProvisioningError, provisioner._frappe_cli, "new-site", "x.localhost")
        run.assert_not_called()

    def test_manual_success_still_blocked(self):
        api.record_job_result(self.job, "Running")
        self.assertRaises(frappe.ValidationError, api.record_job_result, self.job, "Succeeded")

    def test_an_abandoned_build_is_failed_and_its_half_made_site_removed(self):
        """A worker that died mid-build (e.g. the machine restarted) leaves a Running job and part of a site."""
        frappe.db.set_value("SaaS Provisioning Job", self.job, "status", "Running")
        old = frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-(provisioner.STALE_RUNNING + 5))
        frappe.db.sql("UPDATE `tabSaaS Provisioning Job` SET modified = %s WHERE name = %s", (old, self.job))
        calls, fake = self.cli()
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=True):
            provisioner.process_queue()
        self.assertEqual([c[:2] for c in calls if c[0] == "drop-site"], [("drop-site", f"{self.slug}.localhost")])
        job = frappe.db.get_value("SaaS Provisioning Job", self.job, ["status", "last_error"], as_dict=True)
        self.assertEqual(job.status, "Failed")
        self.assertIn(f"The partly created site {self.slug}.localhost was removed", job.last_error)
        progress = api.provisioning_progress(self.slug)["job"]
        self.assertIn("was removed", progress["cleanup"])  # the dialog says what became of it

    def test_operator_mark_failed_while_running_is_respected(self):
        def fake(*args, **kwargs):
            if args[0] == "new-site":  # an operator gives up on the job while the site is still being built
                api.record_job_result(self.job, "Failed", "Stopped by an operator")
            return LISTED if "list-apps" in args else ""
        with patch.object(provisioner, "_frappe_cli", side_effect=fake), patch.object(provisioner, "_site_dir_exists", return_value=False):
            self.assertEqual(provisioner.run(self.job), "Closed by operator")
        self.assertEqual(frappe.db.get_value("SaaS Provisioning Job", self.job, "status"), "Failed")
        self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "status"), "Failed")

    def test_manual_buttons(self):
        # Provision Now on a Pending company hands its queued job over
        self.assertEqual(api.provision_client_now(self.slug)["job"], self.job)
        provisioner.enqueue.assert_called_with(self.job)
        # Process Queue Now hands over queued jobs
        provisioner.enqueue.reset_mock()
        handed = api.process_queue_now()["handed_to_worker"]
        self.assertGreaterEqual(handed, 1)
        self.assertIn(self.job, [c.args[0] for c in provisioner.enqueue.call_args_list])
        # nothing queued: say so instead of failing silently
        frappe.db.set_value("SaaS Provisioning Job", self.job, "status", "Failed")
        self.assertRaises(frappe.ValidationError, api.provision_client_now, self.slug)


class TestLinkExistingSite(TestCase):
    """A company already running on a site made by hand is given that site instead of a new one, under the same rules."""

    def setUp(self):
        frappe.set_user("Administrator")
        self._conf = patch.dict(frappe.local.conf, CONF)
        self._conf.start()
        self.slug = "lnk-" + frappe.generate_hash(length=6).lower()
        self.site = f"{self.slug}.localhost"
        api.register_client("Linked Company", self.slug, "manager@linked.test")

    def tearDown(self):
        self._conf.stop()
        frappe.set_user("Administrator")

    def test_link_an_existing_site(self):
        from pos_control import sites

        free = patch.object(sites, "unlinked_sites", return_value=[self.site])
        has_app = patch.object(sites, "_has_app", return_value=True)
        ready = patch.object(provisioner, "check_ready")
        with free, has_app, ready:
            self.assertRaises(frappe.ValidationError, sites.link_existing_site, self.slug, self.site)  # not approved
            make_eligible(self.slug)
            self.assertRaises(frappe.ValidationError, sites.link_existing_site, self.slug, "not-free.localhost")
            out = sites.link_existing_site(self.slug, self.site)
            self.assertEqual(out["status"], "Active")
            self.assertEqual(frappe.db.get_value("SaaS Client", self.slug, "canonical_site"), self.site)
            self.assertRaises(frappe.ValidationError, sites.link_existing_site, self.slug, self.site)  # has a site now

    def test_a_site_without_supermarket_ke_is_refused(self):
        from pos_control import sites

        make_eligible(self.slug)
        with patch.object(sites, "unlinked_sites", return_value=[self.site]), patch.object(sites, "_has_app", return_value=False):
            self.assertRaises(frappe.ValidationError, sites.link_existing_site, self.slug, self.site)
        self.assertFalse(frappe.db.get_value("SaaS Client", self.slug, "canonical_site"))

    def test_platform_admins_only(self):
        from pos_control import sites

        frappe.set_user("Guest")
        self.assertRaises(frappe.PermissionError, sites.unlinked_sites)


class TestSecrets(TestCase):
    """Secrets come from the environment first (a protected file loaded by supervisor / systemd), then site_config."""

    def test_the_environment_wins_over_site_config(self):
        import os

        from pos_control import config

        # this test sets the environment itself: a SaaS container already has POS_DB_ROOT_PASSWORD
        saved = {k: os.environ.pop(k) for k in ("POS_DB_ROOT_PASSWORD", "POS_DB_ROOT_USERNAME") if k in os.environ}
        self.addCleanup(os.environ.update, saved)
        with patch.dict(frappe.local.conf, {"pos_db_root_password": "from-site-config"}):
            self.assertEqual(config.secret("pos_db_root_password"), ("from-site-config", "site_config"))
            with patch.dict(os.environ, {"POS_DB_ROOT_PASSWORD": "from-env", "POS_DB_ROOT_USERNAME": "pos_provisioner"}):
                self.assertEqual(config.secret("pos_db_root_password"), ("from-env", "environment"))
                self.assertEqual(provisioner._root_args(), ["--db-root-username", "pos_provisioner", "--db-root-password", "from-env"])
        with patch.dict(frappe.local.conf, {"pos_db_root_password": None, "root_password": None}), patch.dict(os.environ, {}, clear=False):
            os.environ.pop("POS_DB_ROOT_PASSWORD", None)
            self.assertEqual(config.secret("pos_db_root_password"), (None, None))
            self.assertRaises(provisioner.ProvisioningError, provisioner._root_password)

    def test_new_site_runs_as_the_configured_account(self):
        import os

        from pos_control.tests.helpers import make_eligible, remove_company

        slug = "sec-" + frappe.generate_hash(length=6).lower()
        api.register_client("Secrets Company", slug, "head@secrets.test")
        make_eligible(slug)
        conf = {"pos_platform_domain": "platform.test", "pos_local_provisioner": 1, "pos_site_domain": "localhost",
                "pos_provision_environment": "development", "pos_provision_allowed_benches": [get_bench_path()]}
        calls = []
        try:
            with patch.dict(frappe.local.conf, conf), patch.object(provisioner, "enqueue"), \
                    patch.dict(os.environ, {"POS_DB_ROOT_USERNAME": "pos_provisioner", "POS_DB_ROOT_PASSWORD": "env-secret"}), \
                    patch.object(provisioner, "_frappe_cli", side_effect=lambda *a, **k: calls.append((a, k)) or (LISTED if "list-apps" in a else "")), \
                    patch.object(provisioner, "_site_dir_exists", return_value=False), patch.object(provisioner, "_database_exists", return_value=False):
                job = api.queue_provisioning(slug, "sec-" + frappe.generate_hash(length=12))
                self.assertEqual(provisioner.run(job), "Succeeded")
            new_site, kwargs = next((a, k) for a, k in calls if a[0] == "new-site")
            self.assertEqual(new_site[new_site.index("--db-root-username") + 1], "pos_provisioner")
            self.assertIn("env-secret", kwargs["secrets_"])  # and it is scrubbed from any output
        finally:
            remove_company(slug)
