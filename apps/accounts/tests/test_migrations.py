from importlib import import_module
from types import SimpleNamespace

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase

from apps.accounts.models import Profile, User


class ProfileMigrationTests(TestCase):
    def test_backfill_creates_missing_profiles_without_replacing_existing_ones(self):
        user = User.objects.create_user("member@example.com")
        other = User.objects.create_user("other@example.com")
        Profile.objects.filter(user=user).delete()
        Profile.objects.filter(user=other).update(display_name="Existing")

        migration = import_module("apps.accounts.migrations.0002_profile")
        apps = MigrationExecutor(connection).loader.project_state(
            [("accounts", "0002_profile")]
        ).apps
        schema_editor = SimpleNamespace(connection=connection)
        migration.create_profiles(apps, schema_editor)
        migration.create_profiles(apps, schema_editor)

        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(Profile.objects.get(user=other).display_name, "Existing")
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
