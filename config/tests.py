import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from unittest import TestCase
from unittest.mock import patch

from django.conf import global_settings, settings
from django.test import Client, override_settings

from apps.common.tasks import ping
from config.celery import app as celery_app


class EnvironmentSettingsTests(TestCase):
    def setUp(self):
        self.environment = os.environ.copy()
        self.environment.pop("DJANGO_DB_POOL", None)
        self.environment.update(
            DJANGO_SECRET_KEY="test-key",
            DJANGO_DEBUG="false",
            DJANGO_ALLOWED_HOSTS="example.test, localhost",
            DJANGO_CSRF_TRUSTED_ORIGINS="https://example.test, http://localhost",
            POSTGRES_DB="test_database",
            POSTGRES_USER="test_user",
            POSTGRES_PASSWORD="test_password",
            POSTGRES_HOST="db.test",
            POSTGRES_PORT="6543",
            TIMEZONE="UTC",
            EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
            EMAIL_HOST="mailpit",
            EMAIL_PORT="1025",
            EMAIL_USE_TLS="false",
            EMAIL_HOST_USER="",
            EMAIL_HOST_PASSWORD="",
            DEFAULT_FROM_EMAIL="Budgie <noreply@budgie.site>",
            SITE_URL="https://example.test/",
            REDIS_HOST="redis.test",
            REDIS_PORT="6380",
            REDIS_PASSWORD="test-redis-password",
        )

    def load_settings(self, **overrides: str) -> dict:
        with patch.dict(os.environ, {**self.environment, **overrides}, clear=True):
            return runpy.run_path(str(Path(__file__).with_name("settings.py")))

    def test_settings_use_environment_values(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import json; from config import settings; "
                "print(json.dumps([settings.DEBUG, settings.ALLOWED_HOSTS, "
                "settings.CSRF_TRUSTED_ORIGINS, settings.DATABASES['default'], "
                "settings.TIME_ZONE, str(settings.STATIC_ROOT)]))",
            ],
            env=self.environment,
            capture_output=True,
            text=True,
            check=True,
        )
        debug, hosts, origins, database, timezone, static_root = json.loads(result.stdout)
        self.assertFalse(debug)
        self.assertEqual(hosts, ["example.test", "localhost"])
        self.assertEqual(origins, ["https://example.test", "http://localhost"])
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["NAME"], "test_database")
        self.assertEqual(database["USER"], "test_user")
        self.assertEqual(database["PASSWORD"], "test_password")
        self.assertEqual(database["HOST"], "db.test")
        self.assertEqual(database["PORT"], "6543")
        self.assertEqual(timezone, "UTC")
        self.assertEqual(
            static_root, str(Path(__file__).resolve().parent.parent / "staticfiles")
        )

    def test_missing_database_password_fails(self):
        del self.environment["POSTGRES_PASSWORD"]
        result = subprocess.run(
            [sys.executable, "-c", "import config.settings"],
            env=self.environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("POSTGRES_PASSWORD", result.stderr)

    def test_email_settings_use_environment_values(self):
        cases = [
            {
                "EMAIL_HOST": "mailpit",
                "EMAIL_PORT": "1025",
                "EMAIL_USE_TLS": "false",
                "EMAIL_HOST_USER": "",
                "EMAIL_HOST_PASSWORD": "",
            },
            {
                "EMAIL_HOST": "smtp.resend.com",
                "EMAIL_PORT": "587",
                "EMAIL_USE_TLS": "true",
                "EMAIL_HOST_USER": "resend",
                "EMAIL_HOST_PASSWORD": "test-resend-key",
            },
        ]
        for values in cases:
            with self.subTest(host=values["EMAIL_HOST"]):
                environment = {**self.environment, **values}
                with patch.dict(os.environ, environment, clear=True):
                    config = runpy.run_path(str(Path(__file__).with_name("settings.py")))

                self.assertEqual(config["EMAIL_BACKEND"], environment["EMAIL_BACKEND"])
                self.assertEqual(config["EMAIL_HOST"], values["EMAIL_HOST"])
                self.assertEqual(config["EMAIL_PORT"], int(values["EMAIL_PORT"]))
                self.assertEqual(config["EMAIL_USE_TLS"], values["EMAIL_USE_TLS"] == "true")
                self.assertEqual(config["EMAIL_HOST_USER"], values["EMAIL_HOST_USER"])
                self.assertEqual(config["EMAIL_HOST_PASSWORD"], values["EMAIL_HOST_PASSWORD"])
                self.assertEqual(config["DEFAULT_FROM_EMAIL"], environment["DEFAULT_FROM_EMAIL"])

    def test_https_settings_in_production_and_development(self):
        cases = [
            ("false", ("HTTP_X_FORWARDED_PROTO", "https"), True, True, "max-age=3600"),
            ("true", None, False, False, None),
        ]
        for debug, proxy_header, session_secure, csrf_secure, hsts in cases:
            with self.subTest(debug=debug):
                environment = self.environment.copy()
                environment["DJANGO_DEBUG"] = debug
                with patch.dict(os.environ, environment, clear=True):
                    config = runpy.run_path(str(Path(__file__).with_name("settings.py")))

                names = (
                    "SECURE_PROXY_SSL_HEADER",
                    "SESSION_COOKIE_SECURE",
                    "CSRF_COOKIE_SECURE",
                    "SECURE_HSTS_SECONDS",
                )
                https_settings = {
                    name: config.get(name, getattr(global_settings, name))
                    for name in names
                }
                self.assertEqual(https_settings["SECURE_PROXY_SSL_HEADER"], proxy_header)
                self.assertEqual(https_settings["SESSION_COOKIE_SECURE"], session_secure)

                with override_settings(ALLOWED_HOSTS=["example.test"], **https_settings):
                    response = Client(
                        HTTP_HOST="example.test",
                        HTTP_X_FORWARDED_PROTO="https",
                    ).get("/accounts/login/")
                    http_response = Client(HTTP_HOST="example.test").get("/accounts/login/")

                self.assertEqual(bool(response.cookies["csrftoken"]["secure"]), csrf_secure)
                self.assertEqual(response.headers.get("Strict-Transport-Security"), hsts)
                self.assertNotIn("Strict-Transport-Security", http_response.headers)

    def test_log_lines_match_gunicorn_format_once(self):
        script = (
            "import logging, django; django.setup(); "
            "logging.getLogger('django.request').error('boom'); "
            "logging.getLogger('apps.common').info('hello')"
        )
        for debug in ("true", "false"):
            with self.subTest(debug=debug):
                self.environment["DJANGO_DEBUG"] = debug
                result = subprocess.run(
                    [sys.executable, "-c", script],
                    env={**self.environment, "DJANGO_SETTINGS_MODULE": "config.settings"},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                lines = result.stderr.splitlines()
                self.assertEqual(len(lines), 2, lines)
                self.assertRegex(
                    lines[0],
                    r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [+-]\d{4}\] \[\d+\] "
                    r"\[ERROR\] django\.request: boom$",
                )
                self.assertRegex(lines[1], r"\[INFO\] apps\.common: hello$")

    def test_debug_template_changes_are_visible(self):
        self.environment["DJANGO_DEBUG"] = "true"
        with TemporaryDirectory() as directory:
            template = Path(directory) / "reload-test.html"
            template.write_text("before")
            script = dedent(
                """
                import sys
                from pathlib import Path

                from config import settings

                settings.TEMPLATES[0]["DIRS"].insert(0, Path(sys.argv[1]))

                import django
                django.setup()

                from django.template.loader import render_to_string

                print(render_to_string("reload-test.html"))
                Path(sys.argv[1], "reload-test.html").write_text("after")
                print(render_to_string("reload-test.html"))
                """
            )
            result = subprocess.run(
                [sys.executable, "-c", script, directory],
                env=self.environment,
                capture_output=True,
                text=True,
                check=True,
            )
        self.assertEqual(result.stdout.splitlines(), ["before", "after"])

    def test_redis_url_encodes_the_password(self):
        config = self.load_settings(REDIS_PASSWORD="p@ss:w/rd")
        with patch.dict(os.environ, {**self.environment, "REDIS_PASSWORD": "p@ss:w/rd"}):
            url = config["redis_url"](1)
        self.assertEqual(url, "redis://:p%40ss%3Aw%2Frd@redis.test:6380/1")

    def test_cache_and_sessions_use_redis(self):
        config = self.load_settings()
        self.assertEqual(
            config["CACHES"]["default"],
            {
                "BACKEND": "django.core.cache.backends.redis.RedisCache",
                "LOCATION": "redis://:test-redis-password@redis.test:6380/0",
            },
        )
        self.assertEqual(config["SESSION_ENGINE"], "django.contrib.sessions.backends.cached_db")

    def test_test_runner_uses_the_test_database(self):
        self.assertEqual(settings.TEST_RUNNER, "config.test_runner.BudgieTestRunner")
        self.assertTrue(settings.CACHES["default"]["LOCATION"].endswith("/3"))

    def test_celery_settings(self):
        config = self.load_settings()
        self.assertEqual(config["CELERY_BROKER_URL"], "redis://:test-redis-password@redis.test:6380/1")
        self.assertEqual(
            config["CELERY_RESULT_BACKEND"], "redis://:test-redis-password@redis.test:6380/2"
        )
        self.assertEqual(config["CELERY_ACCEPT_CONTENT"], ["json"])
        self.assertEqual(config["CELERY_TASK_SERIALIZER"], "json")
        self.assertEqual(config["CELERY_RESULT_SERIALIZER"], "json")
        self.assertEqual(config["CELERY_TIMEZONE"], "UTC")
        self.assertTrue(config["CELERY_TASK_ACKS_LATE"])
        self.assertEqual(config["CELERY_WORKER_PREFETCH_MULTIPLIER"], 1)
        self.assertLess(config["CELERY_TASK_SOFT_TIME_LIMIT"], config["CELERY_TASK_TIME_LIMIT"])
        self.assertGreater(
            config["CELERY_BROKER_TRANSPORT_OPTIONS"]["visibility_timeout"],
            config["CELERY_TASK_TIME_LIMIT"],
        )

    def test_test_runner_uses_an_in_memory_broker(self):
        self.assertEqual(celery_app.conf.broker_url, "memory://")
        self.assertEqual(celery_app.conf.result_backend, "cache+memory://")


    def test_database_pool_only_with_the_flag(self):
        pooled = self.load_settings(DJANGO_DB_POOL="true")["DATABASES"]["default"]
        self.assertEqual(pooled["CONN_MAX_AGE"], 0)
        self.assertEqual(
            pooled["OPTIONS"], {"pool": {"min_size": 1, "max_size": 4, "timeout": 10}}
        )

        persistent = self.load_settings()["DATABASES"]["default"]
        self.assertEqual(persistent["CONN_MAX_AGE"], 60)
        self.assertTrue(persistent["CONN_HEALTH_CHECKS"])
        self.assertNotIn("OPTIONS", persistent)


class PingTaskTests(TestCase):
    def test_ping_returns_pong(self):
        self.assertEqual(ping(), "pong")
