"""Local provisioner: turns queued Create Site jobs into real shop sites on this bench.

For development and single-server setups only. It runs Frappe's own CLI (`new-site`, `list-apps`, `drop-site`)
in a subprocess, so the admin site's worker needs filesystem access to the bench and the database root password.
A production provisioner should run on separate infrastructure with its own credentials.

Admin site_config.json:
    pos_local_provisioner   1 to enable (nothing runs without it)
    pos_db_root_password    password of the MariaDB account that creates shop databases; with
    pos_db_root_username    that account (default root; better a limited one: README, Secrets). Both are
                               read from the environment first (POS_DB_ROOT_PASSWORD / _USERNAME)
    pos_site_domain        shop sites are "<slug>.<this>"; default: the shop's platform domain, so the site's name
                               is its address and nginx needs no per-shop route
    pos_site_apps          apps installed on each shop site; default erpnext, pos_next, supermarket_ke, barcode_resolver
    pos_bench_path          bench to create sites in; default: this bench
    pos_mariadb_user_host_login_scope   where shop databases' logins may connect from ("%" when MariaDB is in a
                               container); default: Frappe's own (this host)
    pos_provision_environment, pos_provision_allowed_benches
                               where this provisioner may build sites (site_config only): see onboarding.py

A job is built only for an approved, commercially eligible shop (onboarding.problems), checked again here on locked
rows; anything else fails the job with the reason. Automated tests cannot run the CLI unless a test opts in.
"""

import os
import secrets
import subprocess

import frappe
from frappe.utils import add_to_date, get_bench_path, now_datetime

from pos_control import config, policy

DEFAULT_APPS = ["erpnext", "pos_next", "supermarket_ke", "barcode_resolver"]
NEW_SITE_TIMEOUT = 45 * 60  # installing ERPNext can take several minutes
STALE_RUNNING = 90  # minutes before a Running job is treated as abandoned


class ProvisioningError(Exception):
    pass


def enabled() -> bool:
    return bool(int(config.get("pos_local_provisioner") or 0))


def site_name(slug: str, domain: str | None = None) -> str:
    """The shop's site folder: <slug>.<pos_site_domain>, or <slug>.<its platform domain> (the usual case)."""
    if not domain:
        from pos_control.api import platform_domain

        domain = platform_domain()
    return f"{slug}.{(config.get('pos_site_domain') or domain).strip('.')}"


def database_name(slug: str) -> str:
    """The shop's database (and its database login): pos_<slug>, e.g. pos_ukulima_house. Taken from the slug, which
    never changes, rather than a domain, which can; at most 52 characters, inside MariaDB's 64."""
    return "pos_" + slug.replace("-", "_")


def _database_exists(name: str) -> bool:
    """Whether MariaDB already has this database or login (never overwritten: new-site would drop and recreate them)."""
    try:
        import pymysql as driver  # Frappe v15
    except ImportError:
        import MySQLdb as driver  # Frappe v16

    conn = driver.connect(host=frappe.conf.db_host or "127.0.0.1", port=int(frappe.conf.db_port or 3306),
                          user=_root_username(), password=_root_password(), connect_timeout=10)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name = %s", (name,))
        if cur.fetchone()[0]:
            return True
        cur.execute("SELECT COUNT(*) FROM mysql.user WHERE user = %s", (name,))
        return bool(cur.fetchone()[0])
    finally:
        conn.close()


def _apps() -> list[str]:
    return config.site_apps() or list(DEFAULT_APPS)


def _bench() -> str:
    return config.get("pos_bench_path") or get_bench_path()


def _root_username() -> str:
    """The MariaDB account that creates shop databases: root, or better a limited one (README: Secrets)."""
    return config.secret("pos_db_root_username")[0] or "root"


def _root_password() -> str:
    password = config.secret("pos_db_root_password")[0]
    if not password:
        raise ProvisioningError("Set POS_DB_ROOT_PASSWORD in the workers' environment (or pos_db_root_password in "
                                "the admin site's site_config.json)")
    return password


def _root_args() -> list[str]:
    """new-site / drop-site / restore arguments for the database account that creates and drops shop databases."""
    return ["--db-root-username", _root_username(), "--db-root-password", _root_password()]


def _frappe_cli(*args, timeout=600, secrets_=()) -> str:
    """Run `frappe <args>` the way bench does, from the bench's sites folder. Returns output; raises with a scrubbed tail."""
    if frappe.flags.in_test and not frappe.flags.pos_cli_in_tests:
        # a test that forgot to mock the CLI must not build (or drop) a real site
        raise ProvisioningError("Automated tests cannot run the Frappe CLI (set frappe.flags.pos_cli_in_tests)")
    bench = _bench()
    cmd = [os.path.join(bench, "env", "bin", "python"), "-m", "frappe.utils.bench_helper", "frappe", *args]
    try:
        result = subprocess.run(cmd, cwd=os.path.join(bench, "sites"), capture_output=True, text=True, timeout=timeout)
        output, code = (result.stdout or "") + (result.stderr or ""), result.returncode
    except subprocess.TimeoutExpired as e:
        output, code = f"{e.stdout or ''}{e.stderr or ''}\nTimed out after {timeout}s", -1
    for secret in secrets_:
        if secret:
            output = output.replace(secret, "********")
    if code != 0:
        raise ProvisioningError(f"`frappe {args[0] if args[0] != '--site' else ' '.join(args[:3])}` failed:\n{output[-3000:]}")
    return output


def _site_dir_exists(site: str) -> bool:
    """Whether the bench already has a folder for this site (tests replace this, not os.path.isdir itself)."""
    return os.path.isdir(os.path.join(_bench(), "sites", site))


def check_ready(site: str) -> None:
    """Independent readiness check: the site answers on its own database and lists every required app."""
    listed = _frappe_cli("--site", site, "list-apps", timeout=120)
    installed = {line.split()[0] for line in listed.splitlines() if line.strip() and not line.startswith(" ")}
    missing = [app for app in ["frappe", *_apps()] if app not in installed]
    if missing:
        raise ProvisioningError(f"Site {site} is missing apps: {', '.join(missing)}")


def set_public_url(site: str, host: str | None = None) -> None:
    """Tell the site its https:// address (its own name, or the shop's main custom domain: pos_control.domains), so links in its emails (password resets, the tenant portal, statements)
    are https. Frappe otherwise builds them from the bare site name as http://, since jobs that send email have no
    request to read the scheme from. Development sites (*.localhost) are served over plain http and are left alone."""
    if site.endswith(".localhost") or site == "localhost":
        return
    _frappe_cli("--site", site, "set-config", "host_name", f"https://{host or site}", timeout=120)


def _site_config_path(site: str) -> str:
    return os.path.join(_bench(), "sites", site, "site_config.json")


def protect_config(site: str) -> None:
    """Only the bench's user may read the new site's site_config.json: it holds the shop's database password and
    encryption key, and the web server (nginx) never needs it."""
    path = _site_config_path(site)
    if os.path.exists(path):
        os.chmod(path, 0o600)


def _set_job(job, status, error=None):
    updates = {"status": status}
    if status == "Running":
        updates["attempts"] = (frappe.db.get_value("SaaS Provisioning Job", job, "attempts") or 0) + 1
        updates["environment"] = frappe.conf.get("pos_provision_environment")
    if status == "Failed":
        updates["last_error"] = (error or "Failed without a message")[:10000]
    frappe.db.set_value("SaaS Provisioning Job", job, updates)


def _set_client(client, status, **values):
    doc = frappe.get_doc("SaaS Client", client)
    doc.update(values)
    if doc.status != status:
        doc.status = status
    doc.flags.ignore_permissions = True
    doc.save()


def run(job: str) -> str:
    """Provision one queued Create Site job (in a background worker). Safe to call repeatedly: only a Queued job is
    picked up. Not whitelisted: the API queues it (api.provision_now) rather than running it inside a web request."""
    if not enabled():
        return "disabled"

    row = frappe.db.get_value("SaaS Provisioning Job", job, ["name", "client", "action", "status"], as_dict=True, for_update=True)
    if not row or row.status != "Queued" or row.action != "Create Site":
        return row.status if row else "missing"
    client = frappe.get_doc("SaaS Client", row.client, for_update=True)
    from pos_control import onboarding

    # a refused shop gets the reason on its job rather than staying Queued with nothing to show for it
    refused = onboarding.problems(client, lock=True, environment=True)
    if refused:
        message = "Refused: " + "; ".join(refused) + "."
        _set_job(job, "Failed", message)
        if client.status == "Pending":  # back to where the shop stands, so it can be fixed and queued again
            _set_client(client.name, "Approved" if onboarding.approved(client) else "Draft")
        frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)
        frappe.log_error(title=f"Provisioning refused for {client.name}", message=message)
        _alert(job, f"The site for {client.company_name} was refused", "; ".join(refused))
        return "refused"

    from pos_control.api import client_domain

    site = site_name(client.slug, client_domain(client))
    _set_job(job, "Running")
    _set_client(client.name, "Provisioning")
    frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)

    created = False
    password = None
    try:
        root = _root_password()
        if _site_dir_exists(site):
            raise ProvisioningError(f"Site {site} already exists on this bench; refusing to overwrite it")
        database = database_name(client.slug)
        if _database_exists(database):
            raise ProvisioningError(f"A database or database login named {database} already exists; refusing to overwrite it")
        password = secrets.token_urlsafe(14)
        args = ["new-site", site, *_root_args(), "--admin-password", password, "--db-name", database]
        scope = frappe.conf.get("pos_mariadb_user_host_login_scope")  # e.g. "%" when MariaDB runs in a container
        if scope:
            args += ["--mariadb-user-host-login-scope", scope]
        for app in _apps():
            args += ["--install-app", app]
        created = True
        _frappe_cli(*args, timeout=NEW_SITE_TIMEOUT, secrets_=(root, password))
        check_ready(site)
        set_public_url(site)
        from pos_control import plans

        plans.apply(site, client.name)  # the plan's till limit and the brand, read by supermarket_ke on the site
        protect_config(site)
    except Exception as e:
        frappe.db.rollback()
        message = str(e) if isinstance(e, ProvisioningError) else frappe.get_traceback()
        if created:
            message += _drop_partial_site(site)
        _set_job(job, "Failed", message)
        _set_client(client.name, "Failed")
        frappe.db.commit()
        frappe.log_error(title=f"Provisioning failed for {client.name}", message=message)
        _alert(job, f"Creating the site for {client.company_name} failed", message)
        return "Failed"

    # An operator may have marked the job Failed while it ran (e.g. thinking the worker was stuck): their call stands
    if frappe.db.get_value("SaaS Provisioning Job", job, "status", for_update=True) != "Running":
        frappe.log_error(title=f"Provisioning of {client.name} finished after the job was closed",
                         message=f"Site {site} was created and passed its checks, but {job} is no longer Running. "
                                 "Review it: drop the site or queue the shop again.")
        frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)
        return "Closed by operator"

    subdomain = f"{client.slug}.{client_domain(client)}"
    # direct: the site folder answers to this name itself (or a development site, which cannot be checked live);
    # otherwise nginx routes the name to the site (domains.routes) and it goes live once the check passes
    direct = subdomain == site or site.endswith(".localhost")
    _set_job(job, "Succeeded")
    _set_client(client.name, "Active", canonical_site=site, database_name=database_name(client.slug),
                site_admin_password=password,  # Password field: saved encrypted
                primary_domain=client.primary_domain or (subdomain if direct and frappe.db.exists("SaaS Domain", subdomain) else None))
    if direct and frappe.db.get_value("SaaS Domain", subdomain, "status") == "Verified":
        frappe.db.set_value("SaaS Domain", subdomain, {"status": "Active", "is_primary": 1})
    frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)
    from pos_control import domains

    domains.refresh()  # a custom domain verified before the site existed is routed now
    if not direct and frappe.db.exists("SaaS Domain", subdomain):
        domains.try_activate(subdomain)  # an address on another platform domain: live-checked, then the main address
    from pos_control import welcome

    welcome.after_provisioning(client.name)  # the shop's contact gets the address and a set-password link
    frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)
    return "Succeeded"


def _alert(job, title, detail):
    """A failed or refused site build is something a platform admin must act on (pos_control.alerts)."""
    from pos_control.alerts import notify_admins

    first = next((line.strip() for line in (detail or "").splitlines()
                  if line.strip() and not line.startswith(("Traceback", "  File", "    "))), "")
    notify_admins(title, frappe.utils.escape_html(first[:500]) + "<br>Open the job for the full error; the shop's "
                  "form has Retry Provisioning.", "SaaS Provisioning Job", job)


def _drop_partial_site(site) -> str:
    """Remove what a failed new-site left behind so the shop can be retried cleanly."""
    if not _site_dir_exists(site):
        return ""
    try:
        _frappe_cli("drop-site", site, *_root_args(), "--no-backup", "--force",
                    timeout=600, secrets_=(_root_password(),))
        return f"\n\nThe partly created site {site} was removed."
    except Exception as e:
        return f"\n\nCould not remove the partly created site {site}: {e}"


def enqueue(job: str):
    """Hand a job to a background worker (long queue) once the request that queued it has committed."""
    if enabled():
        frappe.enqueue("pos_control.provisioner.run", queue="long", timeout=NEW_SITE_TIMEOUT + 600, job=job,
                       enqueue_after_commit=True, job_id=f"pos-provision-{job}", deduplicate=True)


def process_queue() -> int:
    """Scheduler safety net: pick up jobs no worker took, and fail jobs a dead worker left Running.
    Returns how many jobs were handed to a worker (the Process Queue Now button reports it)."""
    if not enabled():
        return 0
    cutoff = add_to_date(now_datetime(), minutes=-STALE_RUNNING)
    for name in frappe.get_all("SaaS Provisioning Job", filters={"status": "Running", "action": "Create Site",
                                                                  "modified": ("<", cutoff)}, pluck="name"):
        client = frappe.db.get_value("SaaS Provisioning Job", name, "client")
        message = f"No progress for {STALE_RUNNING} minutes; the worker probably stopped. Queue it again."
        # STALE_RUNNING is past the worker's own time limit, so nothing is still building: remove what it left half
        # made, or the retry would refuse with "site already exists". A shop that has its site keeps it.
        slug, has_site = frappe.db.get_value("SaaS Client", client, ["slug", "canonical_site"]) or (None, None)
        if slug and not has_site:
            from pos_control.api import client_domain

            message += _drop_partial_site(site_name(slug, client_domain(client)))
        _set_job(name, "Failed", message)
        _alert(name, f"The site build for {frappe.db.get_value('SaaS Client', client, 'company_name') or client} was abandoned", message)
        if policy.can_move(policy.TENANT_TRANSITIONS, frappe.db.get_value("SaaS Client", client, "status"), "Failed"):
            _set_client(client, "Failed")
    frappe.db.commit()  # nosemgrep  (commit is intended: a worker / scheduler step that must persist on its own before the next)
    handed = 0
    for job in frappe.get_all("SaaS Provisioning Job", filters={"status": "Queued", "action": "Create Site"},
                              pluck="name", order_by="creation"):
        enqueue(job)
        handed += 1
    return handed
