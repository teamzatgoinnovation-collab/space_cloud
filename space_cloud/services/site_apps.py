"""Install / uninstall a bench app on an existing site, on behalf of the site's owner.

Ownership is checked by the API caller (_ensure_site_access); this module only decides whether
the requested change is allowed, then queues the existing bench_manager deployment job. No
repository is ever passed through: customers can only add apps already on the bench."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime

from space_cloud.jobs import bench_manager
from space_cloud.services import bench_client

# Platform apps are never offered on a customer's site; the framework can't be removed.
PLATFORM_APPS = frozenset({"frappe", "space", "space_cloud", "zatgo_space", "zatgo_hub"})
# Merged into zatgo_core: still on the bench, but never newly installed (removing one stays allowed).
RETIRED_APPS = frozenset({"chat_ai", "tracker", "saas_theme", "vansalex_web", "modifyme", "language_switcher"})


def _check_site(site) -> None:
	if site.status != "Active":
		frappe.throw(_("Site must be Active"))
	# Jobs time out after 2 hours, so an older Queued/Running row is a dead one and must not block the site.
	recent = add_to_date(now_datetime(), hours=-2)
	if frappe.db.exists("Space Deployment Job",
			{"site": site.name, "status": ["in", ["Queued", "Running"]], "modified": [">", recent]}):
		frappe.throw(_("Another task is already running for this site. Please wait for it to finish."))


def install(site, app_package: str) -> dict:
	pkg = (app_package or "").strip()
	_check_site(site)
	if pkg in PLATFORM_APPS | RETIRED_APPS or pkg not in bench_client.list_bench_apps(site.server):
		frappe.throw(_("That app cannot be installed."))
	if pkg in bench_client.list_apps_on_site(site.server, site.domain):
		frappe.throw(_("That app is already installed."))
	return bench_manager.enqueue_install_app(site.name, pkg)


def uninstall(site, app_package: str) -> dict:
	pkg = (app_package or "").strip()
	_check_site(site)
	if pkg == "frappe" or pkg not in bench_client.list_apps_on_site(site.server, site.domain):
		frappe.throw(_("That app cannot be removed."))
	return bench_manager.enqueue_uninstall_app(site.name, pkg)


def update(site) -> dict:
	_check_site(site)
	return bench_manager.enqueue_migrate_site(site.name)
