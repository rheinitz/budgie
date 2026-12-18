from importlib import import_module
from types import SimpleNamespace

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase

from apps.accounts.models import User
from apps.categories.models import Type


class OwnershipMigrationTests(TestCase):
    def setUp(self):
        self.migration = import_module("apps.categories.migrations.0002_type_owner")
        self.apps = MigrationExecutor(connection).loader.project_state(
            [
                ("categories", "0001_initial"),
                ("tags", "0001_initial"),
                ("transactions", "0001_initial"),
            ]
        ).apps
        self.schema_editor = SimpleNamespace(connection=connection)

    def test_allows_an_empty_budget(self):
        self.migration.require_empty_budget(self.apps, self.schema_editor)

    def test_refuses_to_run_when_budget_records_exist(self):
        user = User.objects.create_user("member@example.com")
        Type.objects.create(owner=user, category="expense", name="Rent")

        with self.assertRaisesMessage(RuntimeError, "requires an empty budget"):
            self.migration.require_empty_budget(self.apps, self.schema_editor)
