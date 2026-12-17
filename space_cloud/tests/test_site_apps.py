"""Customer app install/uninstall on an existing site: the guard rules, with the bench and DB faked."""

from __future__ import annotations

import unittest
from unittest import mock

import frappe

from space_cloud.services import site_apps


class _Refused(Exception):
	pass


def _throw(msg, *a, **kw):
	raise _Refused(str(msg))


def _site(status="Active"):
	doc = mock.Mock(status=status, server="srv1", domain="acme.zatgoinnovation.com")
	doc.name = "acme"
	return doc


class TestSiteApps(unittest.TestCase):
	def setUp(self):
		self.db = mock.Mock()
		self.db.exists.return_value = None
		patches = [
			mock.patch.object(site_apps.frappe, "throw", side_effect=_throw),
			mock.patch.object(site_apps.frappe, "db", self.db, create=True),
			mock.patch.object(site_apps, "_", side_effect=lambda s: s),
			mock.patch.object(site_apps, "now_datetime", return_value=None),
			mock.patch.object(site_apps, "add_to_date", return_value="2026-01-01 00:00:00"),
			mock.patch.object(site_apps.bench_client, "list_bench_apps",
				return_value=["frappe", "erpnext", "zatca_erpgulf", "space"]),
			mock.patch.object(site_apps.bench_client, "list_apps_on_site", return_value=["frappe", "erpnext"]),
		]
		self.install = mock.patch.object(site_apps.bench_manager, "enqueue_install_app",
			return_value={"ok": True, "job": "J1"})
		self.uninstall = mock.patch.object(site_apps.bench_manager, "enqueue_uninstall_app",
			return_value={"ok": True, "job": "J2"})
		for p in patches:
			p.start()
		self.enqueue_install = self.install.start()
		self.enqueue_uninstall = self.uninstall.start()
		self.addCleanup(mock.patch.stopall)

	def test_install_queues_the_job_without_any_repository(self):
		self.assertEqual(site_apps.install(_site(), "zatca_erpgulf")["job"], "J1")
		self.enqueue_install.assert_called_once_with("acme", "zatca_erpgulf")

	def test_install_refuses_platform_apps_unknown_apps_and_duplicates(self):
		for pkg in ("space", "frappe", "not_on_bench", "erpnext", "../etc", ""):
			with self.subTest(pkg=pkg), self.assertRaises(_Refused):
				site_apps.install(_site(), pkg)
		self.enqueue_install.assert_not_called()

	def test_retired_apps_cannot_be_installed_but_can_still_be_removed(self):
		for pkg in ("chat_ai", "tracker", "saas_theme", "vansalex_web", "modifyme", "language_switcher"):
			with self.subTest(pkg=pkg), \
					mock.patch.object(site_apps.bench_client, "list_bench_apps", return_value=[pkg]):
				with self.assertRaises(_Refused):
					site_apps.install(_site(), pkg)
				with mock.patch.object(site_apps.bench_client, "list_apps_on_site", return_value=["frappe", pkg]):
					site_apps.uninstall(_site(), pkg)
		self.enqueue_install.assert_not_called()

	def test_install_refuses_an_inactive_site(self):
		with self.assertRaises(_Refused):
			site_apps.install(_site("Suspended"), "zatca_erpgulf")
		self.enqueue_install.assert_not_called()

	def test_only_one_job_at_a_time_per_site(self):
		self.db.exists.return_value = "JOB-RUNNING"
		with self.assertRaises(_Refused):
			site_apps.install(_site(), "zatca_erpgulf")
		self.enqueue_install.assert_not_called()

	def test_uninstall_queues_the_job_but_never_for_framework_or_missing_apps(self):
		self.assertEqual(site_apps.uninstall(_site(), "erpnext")["job"], "J2")
		for pkg in ("frappe", "zatca_erpgulf"):
			with self.subTest(pkg=pkg), self.assertRaises(_Refused):
				site_apps.uninstall(_site(), pkg)
		self.enqueue_uninstall.assert_called_once_with("acme", "erpnext")


if __name__ == "__main__":
	unittest.main()
