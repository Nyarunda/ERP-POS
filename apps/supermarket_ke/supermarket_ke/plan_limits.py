"""Plan limits on a shop's site run by the ERP-POS Control Center.

The Control Center writes the shop's plan into this site's site_config.json (pos_control.plans):
`ske_max_tills` is how many tills (enabled POS Profiles) the plan allows; 0 or unset means no limit, as on a shop that
runs its own server. Enabling or adding a till beyond the limit is refused.
"""

import frappe
from frappe import _
from frappe.utils import cint


def max_tills() -> int:
	return cint(frappe.conf.get("ske_max_tills"))


def validate_pos_profile(doc, method=None):
	limit = max_tills()
	if not limit or doc.disabled:
		return
	others = frappe.db.count("POS Profile", {"disabled": 0, "name": ("!=", doc.name or "")})
	if others + 1 > limit:
		brand = frappe.conf.get("ske_brand") or "your provider"
		contact = frappe.conf.get("ske_support_email")
		frappe.throw(
			_("Your plan ({0}) allows {1} till(s), and {2} already enabled. Disable a till, or contact {3}{4} to upgrade.").format(
				frappe.conf.get("ske_plan") or _("current plan"),
				limit,
				others,
				brand,
				f" ({contact})" if contact else "",
			),
			title=_("Till limit reached"),
		)
