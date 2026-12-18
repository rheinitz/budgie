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

from django.conf import global_settings
from django.test import Client, override_settings


class EnvironmentSettingsTests(TestCase):
    def setUp(self):
        self.environment = os.environ.copy()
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
        )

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
