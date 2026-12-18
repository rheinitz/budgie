from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import SimpleTestCase, TestCase
from django.test.client import AsyncClient
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import Role
from apps.reports.choices import ExportStatus
from apps.reports.models import Export
from apps.reports.views import MAX_STATUS_WAIT, parse_wait


class ParseWaitTests(SimpleTestCase):
    def test_wait_is_clamped(self):
        cases = {"": 0, "abc": 0, "-5": 0, "0": 0, "7": 7, "999": MAX_STATUS_WAIT}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_wait(value), expected)


class ExportStatusTests(TestCase):
    # Set by Django for every test; Pylance's bundled stubs omit it.
    async_client: AsyncClient

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("status@example.com")
        cls.other = User.objects.create_user("other@example.com")
        cls.support = User.objects.create_user("support@example.com", is_staff=True)
        cls.support.groups.set([Group.objects.get(name=Role.SUPPORT)])
        cls.export = Export.objects.create(owner=cls.user, row_count=None)

    def status_url(self, export=None):
        return reverse("reports:export_status", args=[(export or self.export).pk])

    async def test_wait_zero_returns_the_current_status(self):
        await self.async_client.aforce_login(self.user)

        response = await self.async_client.get(self.status_url(), {"wait": "0"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.json(), {
            "status": "pending", "row_count": None, "error": "", "download_url": None,
        })

    async def test_returns_as_soon_as_the_export_finishes(self):
        await self.async_client.aforce_login(self.user)
        sleeps = []

        async def finish_while_sleeping(seconds):
            sleeps.append(seconds)
            await Export.objects.filter(pk=self.export.pk).aupdate(
                status=ExportStatus.READY, row_count=4
            )

        with patch("apps.reports.views.asyncio.sleep", side_effect=finish_while_sleeping):
            response = await self.async_client.get(self.status_url(), {"wait": "20"})

        self.assertEqual(sleeps, [1])
        self.assertEqual(response.json(), {
            "status": "ready", "row_count": 4, "error": "",
            "download_url": reverse("reports:export_download", args=[self.export.pk]),
        })

    async def test_stops_waiting_at_the_deadline(self):
        await self.async_client.aforce_login(self.user)
        sleeps = []

        async def record_sleep(seconds):
            sleeps.append(seconds)

        with (
            patch("apps.reports.views.asyncio.sleep", side_effect=record_sleep),
            patch("apps.reports.views.monotonic", side_effect=[0.0, 1.0, 2.0, 3.0]),
        ):
            response = await self.async_client.get(self.status_url(), {"wait": "3"})

        self.assertEqual(response.json()["status"], "pending")
        self.assertEqual(sleeps, [1, 1])

    async def test_another_users_export_is_not_found(self):
        await self.async_client.aforce_login(self.other)

        response = await self.async_client.get(self.status_url())

        self.assertEqual(response.status_code, 404)

    async def test_permission_is_required(self):
        await self.async_client.aforce_login(self.support)

        response = await self.async_client.get(self.status_url())

        self.assertEqual(response.status_code, 403)

    async def test_anonymous_users_are_sent_to_login(self):
        response = await self.async_client.get(self.status_url())

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])
