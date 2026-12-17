"""A suspended shop's site answers every request with "service suspended": pages, the desk, the till (/pos) and the
API, logins included.

The ERP-POS Control Center (platform/pos_control, suspension.py) suspends a shop by setting `pos_suspended` (and
pausing the scheduler) in the site's site_config.json, and clears it on resume. This check runs before every request
(hooks.before_request), so users already signed in are stopped on their next click, and the till's API calls fail with
a clear message. Stylesheets and images still load. A site that was never suspended pays only for reading one
file's modification time.
"""

import json
import os

import frappe
from werkzeug.exceptions import HTTPException
from werkzeug.wrappers import Response

PASS_THROUGH = ("/assets/", "/files/", "/favicon.ico", "/robots.txt")
DEFAULT_MESSAGE = "This service is suspended. Contact your provider to restore it."

_seen = {}  # site_config.json path -> (modified time, its contents): re-read only when the file changes


def _site_config():
	"""This site's site_config.json as it is on disk now. Frappe's own copy for web requests (frappe.conf) can be cached
	per worker, too long for a suspension (or a resumption) to wait."""
	path = os.path.join(frappe.local.site_path, "site_config.json")
	try:
		mtime = os.stat(path).st_mtime_ns
	except OSError:
		return frappe.conf
	hit = _seen.get(path)
	if not hit or hit[0] != mtime:
		try:
			# nosemgrep  (the site's own site_config.json, a fixed path)
			with open(path) as f:
				hit = (mtime, frappe._dict(json.load(f)))
		except (OSError, ValueError):  # half-written by set-config: use what Frappe has
			return frappe.conf
		_seen[path] = hit
	return hit[1]


def suspended() -> bool:
	return bool(_site_config().get("pos_suspended"))


def check():
	"""before_request: refuse everything while the site is suspended."""
	if not getattr(frappe.local, "request", None) or not suspended():
		return
	path = frappe.local.request.path or "/"
	if path.startswith(PASS_THROUGH):
		return
	conf = _site_config()
	info = conf.get("pos_suspension") if isinstance(conf.get("pos_suspension"), dict) else {}
	message = conf.get("pos_suspended_message") or DEFAULT_MESSAGE
	contact = info.get("email") or conf.get("pos_support_email") or ""
	accept = frappe.get_request_header("Accept") or ""
	headers = {"Retry-After": "3600", "Cache-Control": "no-store"}
	if path.startswith("/api/") or "application/json" in accept:
		body = json.dumps(
			{
				"exc_type": "ServiceSuspended",
				"message": message,
				"_server_messages": json.dumps([json.dumps({"message": message, "title": "Service suspended"})]),
				"contact": contact,
				**{k: info.get(k) for k in ("reason", "phone") if info.get(k)},
			}
		)
		raise HTTPException(response=Response(body, status=503, mimetype="application/json", headers=headers))
	raise HTTPException(
		response=Response(page(info, message, contact), status=503, mimetype="text/html", headers=headers)
	)


def page(info, message=DEFAULT_MESSAGE, contact=""):
	"""The suspended page: the shop's records are safe; the reason and how to reach the provider."""
	esc = frappe.utils.escape_html
	color = info.get("color") or "#0f766e"
	shop = info.get("company") or ""
	brand = info.get("brand") or "ERP-POS"
	rows = []
	if info.get("reason"):
		rows.append(("Reason", esc(info["reason"])))
	reach = []
	if contact:
		reach.append(f'<a href="mailto:{esc(contact)}">{esc(contact)}</a>')
	if info.get("phone"):
		reach.append(f'<a href="tel:{esc(info["phone"].replace(" ", ""))}">{esc(info["phone"])}</a>')
	if reach:
		rows.append((f"Contact {esc(brand)}", " · ".join(reach)))
	details = "".join(f'<div class="row"><div class="k">{k}</div><div>{v}</div></div>' for k, v in rows)
	since = f'<p class="muted">Suspended since {esc(info["since"])}.</p>' if info.get("since") else ""
	return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Service suspended{" · " + esc(shop) if shop else ""}</title>
<style>
body{{margin:0;font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;background:#f4f7f6;color:#14243d}}
.card{{max-width:560px;margin:8vh auto;background:#fff;border:1px solid #e1e7e5;border-radius:12px;overflow:hidden}}
.band{{background:{esc(color)};color:#fff;padding:16px 24px;font-weight:700}}
.body{{padding:24px}} h1{{font-size:22px;margin:0 0 8px}} p{{line-height:1.55;margin:0 0 12px}}
.muted{{color:#5b6b82;font-size:14px}} .details{{margin-top:20px;border-top:1px solid #e6ebf2;padding-top:16px}}
.row{{display:flex;gap:12px;padding:6px 0;font-size:14px}} .k{{flex:0 0 120px;color:#5b6b82}} a{{color:{esc(color)}}}
</style></head><body><div class="card"><div class="band">{esc(shop or brand)}</div><div class="body">
<h1>This service is suspended</h1><p>{esc(message)}</p>
<p class="muted">Your sales, stock and records are safe and will be there when the service is restored.</p>{since}
{f'<div class="details">{details}</div>' if details else ""}
</div></div></body></html>"""
