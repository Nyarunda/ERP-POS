"""End-to-end check of the Control Center on a real bench: it builds a real shop site, then removes it.

Run on the admin site, with the local provisioner allowed on this bench:

    bench --site <admin site> execute pos_control.tests.e2e.run

The admin site's site_config.json needs pos_local_provisioner 1, pos_provision_environment development,
pos_provision_allowed_benches [<this bench>], pos_platform_domain (e.g. localhost) and the database root password
(POS_DB_ROOT_PASSWORD in the environment, or pos_db_root_password). Takes 5 to 15 minutes. Exits 1 on any failure.

Covers acceptance 3, 5, 6, 7 (the site's plan values; the till refusal itself is in supermarket_ke's smoke test), 8,
9 and 10.
"""

import json
import os
import subprocess
import sys
import time
import traceback

import frappe

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append((bool(ok), label, detail))
    print(("  PASS  " if ok else "  FAIL  ") + label + ("" if ok or not detail else f"  ({detail})"), flush=True)
    return bool(ok)


def _http(site, path):
    """GET path on site through Frappe's WSGI app, in a separate process (as nginx would route it). Returns the status."""
    from pos_control import provisioner

    bench = provisioner._bench()
    code = (
        "import sys; from werkzeug.test import Client; from frappe.app import application; "
        f"r = Client(application).get({path!r}, headers={{'Host': {site!r}}}); print('STATUS', r.status_code)"
    )
    out = subprocess.run([os.path.join(bench, "env", "bin", "python"), "-c", code], cwd=os.path.join(bench, "sites"),
                         capture_output=True, text=True, timeout=120)
    for line in (out.stdout or "").splitlines():
        if line.startswith("STATUS "):
            return int(line.split()[1])
    return None


def _site_config(site):
    """The site's config as on disk. Frappe rewrites the file in place, so a reader can catch it half-written while a
    background job is changing it: read again."""
    from pos_control import sites

    for _ in range(20):
        try:
            with open(os.path.join(sites.site_dir(site), "site_config.json")) as f:
                return json.load(f)
        except ValueError:
            time.sleep(0.5)
    raise RuntimeError(f"{site}/site_config.json stayed unreadable")


def _wait_for(fn, seconds=60):
    """True as soon as fn() is, within `seconds` (background jobs may still be writing)."""
    end = time.time() + seconds
    while time.time() < end:
        if fn():
            return True
        time.sleep(1)
    return bool(fn())


def _onboard(name, slug, email, **kw):
    from pos_control import wizard

    args = {"company_name": name, "admin_email": email, "plan": "Starter", "slug": slug, "start": "Free trial",
            "trial_days": 14, "when": "build", **kw}
    return wizard.onboard_company(**args)


def run():
    from pos_control import api, domains, plans, provisioner
    from pos_control.tests.helpers import remove_company

    frappe.set_user("Administrator")
    stamp = frappe.generate_hash(length=5).lower()
    slug, bad = f"e2e-shop-{stamp}", f"e2e-fail-{stamp}"
    built = failed_site = None
    started = time.time()
    try:
        print("Control Center end-to-end", flush=True)
        check("local provisioner is on", provisioner.enabled(), "set pos_local_provisioner 1")
        from pos_control import onboarding

        check("this bench may build sites", not onboarding.environment_problem(), onboarding.environment_problem())

        # acceptance 3: refused without approval / eligibility
        api.register_client("E2E Unapproved", f"e2e-unapp-{stamp}", "owner@e2e-unapproved.co.ke")
        try:
            api.queue_provisioning(f"e2e-unapp-{stamp}", f"e2e-{stamp}-unapproved")
            check("an unapproved shop is refused", False, "it was queued")
        except frappe.ValidationError:
            check("an unapproved shop is refused", True)
        frappe.db.rollback()

        # acceptance 5: onboard on a free trial and build
        r = _onboard(f"E2E Shop {stamp}", slug, f"owner@{slug}.co.ke")
        frappe.db.commit()
        check("onboarding queued a site job", r.get("job"), r.get("warnings"))
        print(f"  building {r['host']} (several minutes)...", flush=True)
        from unittest.mock import patch

        with patch.object(frappe, "sendmail") as sendmail:  # the email is captured, not sent
            outcome = provisioner.run(r["job"])
        frappe.db.rollback()  # see what the provisioner committed
        client = frappe.get_doc("SaaS Client", slug)
        built = client.canonical_site
        job = frappe.db.get_value("SaaS Provisioning Job", r["job"], ["status", "last_error"], as_dict=True)
        check("the build succeeded", outcome == "Succeeded" and job.status == "Succeeded", (job.last_error or "")[:300])
        check("the shop is Active with its site", client.status == "Active" and built == r["host"], f"{client.status} {built}")
        if built:
            provisioner.check_ready(built)
            check("the site has ERPNext, POSNext, supermarket_ke and barcode_resolver", True)
            check("its database is named after the shop", client.database_name == "pos_" + slug.replace("-", "_"))

            # acceptance 6: the owner's account
            out = provisioner._frappe_cli("--site", built, "execute", "frappe.get_roles", "--args",
                                          repr([f"owner@{slug}.co.ke"]), timeout=120)
            check("the shop's owner has System Manager and the till roles",
                  "System Manager" in out and "POSNext Cashier" in out, out[-300:])
            mail = sendmail.call_args.kwargs if sendmail.called else {}
            check("the welcome email goes to the owner with the address and a set-password link",
                  mail.get("recipients") == [f"owner@{slug}.co.ke"] and built in mail.get("message", "")
                  and "update-password?key=" in mail.get("message", "") and client.welcome_sent_on, str(mail)[:300])

            # acceptance 7: the plan on the site
            conf = _site_config(built)
            check("the site knows its plan (Starter, 1 till)", (conf.get("ske_plan"), conf.get("ske_max_tills")) == ("Starter", 1),
                  f"{conf.get('ske_plan')} {conf.get('ske_max_tills')}")
            sub = frappe.get_doc("SaaS Subscription", client.subscription)
            sub.plan = "Business"
            sub.save()
            frappe.db.commit()
            plans.after_plan_change(slug)  # what the queued job does (the job itself may run at the same time)
            check("a plan change reaches the site (3 tills)",
                  _wait_for(lambda: _site_config(built).get("ske_max_tills") == 3))

            # acceptance 10: HTTPS certificates only for our names
            check("TLS allowed for the shop", domains.allowed(built))
            check("TLS allowed for the admin site", domains.allowed(frappe.local.site))
            check("TLS refused for an unknown name", not domains.allowed(f"unknown-{stamp}.localhost"))

            # acceptance 8: suspend and resume
            check("the site answers before suspension", _http(built, "/api/method/ping") == 200)
            api.set_client_status(slug, "Suspended", reason="E2E test")
            frappe.db.commit()
            _wait_for(lambda: _site_config(built).get("pos_suspended"), 30)
            conf = _site_config(built)
            check("suspending writes the block and pauses the scheduler", conf.get("pos_suspended") and conf.get("pause_scheduler"))
            check("a suspended site answers 503 (API)", _http(built, "/api/method/ping") == 503)
            check("a suspended site answers 503 (the till page)", _http(built, "/pos") == 503)
            check("TLS still allowed while suspended (to show the page)", domains.allowed(built))
            api.set_client_status(slug, "Active")
            frappe.db.commit()
            check("resuming opens it again", _http(built, "/api/method/ping") == 200)

        # acceptance 9: a failed build is cleaned up and can be retried
        r2 = _onboard(f"E2E Fail {stamp}", bad, f"owner@{bad}.co.ke")
        frappe.db.commit()
        failed_site = r2["host"]
        real_apps = provisioner._apps
        provisioner._apps = lambda: ["erpnext", "no_such_app_e2e"]
        try:
            print(f"  building {failed_site} with an app that does not exist...", flush=True)
            outcome = provisioner.run(r2["job"])
        finally:
            provisioner._apps = real_apps
        frappe.db.rollback()
        job = frappe.db.get_value("SaaS Provisioning Job", r2["job"], ["status", "last_error"], as_dict=True)
        check("the failed build is marked Failed with the reason", outcome == "Failed" and job.status == "Failed" and job.last_error)
        check("the half-made site was removed", not provisioner._site_dir_exists(failed_site))
        check("the shop is Failed", frappe.db.get_value("SaaS Client", bad, "status") == "Failed")
        from pos_control.alerts import platform_admins

        alerted = frappe.db.exists("Notification Log", {"document_type": "SaaS Provisioning Job", "document_name": r2["job"]})
        check("platform admins were alerted", alerted or not platform_admins(), "no alert")
        retry = api.queue_provisioning(bad, f"e2e-{stamp}-retry")
        check("Retry queues a new job", retry and retry != r2["job"])
        frappe.db.rollback()
    except Exception:
        check("no unexpected error", False, traceback.format_exc()[-1500:])
    finally:
        # never leave test sites or records behind
        for site in (built, failed_site):
            if site and provisioner._site_dir_exists(site):
                try:
                    provisioner._drop_partial_site(site)
                except Exception:
                    print(f"  could not drop {site}", flush=True)
        for s in (slug, bad, f"e2e-unapp-{stamp}"):
            remove_company(s)
    failed = [label for ok, label, _ in RESULTS if not ok]
    minutes = (time.time() - started) / 60
    print(("CONTROL CENTER E2E PASSED" if not failed else f"CONTROL CENTER E2E FAILED: {len(failed)} of {len(RESULTS)}")
          + f": {len(RESULTS)} checks in {minutes:.1f} min", flush=True)
    if failed:
        sys.exit(1)
