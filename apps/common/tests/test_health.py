import asyncio
import time
from unittest.mock import patch

from django.test import TestCase
from django.test.client import AsyncClient
from django.urls import reverse


async def healthy():
    return True


async def unhealthy():
    return False


async def broken():
    raise ConnectionError("unreachable")


class HealthTests(TestCase):
    # Set by Django for every test; Pylance's bundled stubs omit it.
    async_client: AsyncClient

    url = reverse("common:health")

    def setUp(self):
        # The test runner's in-memory broker has no worker to answer pings.
        patcher = patch("apps.common.health.check_worker", healthy)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_all_ok_for_anonymous_users(self):
        response = await self.async_client.get(self.url)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["checks"], {"database": "ok", "redis": "ok", "worker": "ok"})
        self.assertIsInstance(data["duration_ms"], int)
        self.assertIn("no-store", response["Cache-Control"])

    async def test_each_failing_check_returns_503(self):
        for name in ("database", "redis", "worker"):
            for failure in (unhealthy, broken):
                with self.subTest(check=name, failure=failure.__name__):
                    with patch(f"apps.common.health.check_{name}", failure):
                        response = await self.async_client.get(self.url)

                    self.assertEqual(response.status_code, 503)
                    data = response.json()
                    self.assertEqual(data["status"], "degraded")
                    self.assertEqual(data["checks"][name], "error")
                    self.assertNotIn("unreachable", response.content.decode())

    async def test_a_check_past_the_timeout_counts_as_an_error(self):
        async def hang():
            await asyncio.sleep(1)
            return True

        with (
            patch("apps.common.health.CHECK_TIMEOUT", 0.05),
            patch("apps.common.health.check_redis", hang),
        ):
            response = await self.async_client.get(self.url)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["redis"], "error")

    async def test_checks_run_concurrently(self):
        async def slow():
            await asyncio.sleep(0.3)
            return True

        with (
            patch("apps.common.health.check_database", slow),
            patch("apps.common.health.check_redis", slow),
            patch("apps.common.health.check_worker", slow),
        ):
            started = time.perf_counter()
            response = await self.async_client.get(self.url)
            elapsed = time.perf_counter() - started

        self.assertEqual(response.status_code, 200)
        self.assertLess(elapsed, 0.6)

    async def test_only_get_is_allowed(self):
        response = await self.async_client.post(self.url)

        self.assertEqual(response.status_code, 405)
