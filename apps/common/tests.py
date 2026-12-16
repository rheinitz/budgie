import os
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import TestCase

from apps.categories.models import Type
from apps.common.models import SeedFile
from apps.tags.models import Tag


class SeedCommandTests(TestCase):
    def run_seed(self, directory: str | Path) -> str:
        output = StringIO()
        with patch.dict(os.environ, {"SEED_DIR": str(directory)}):
            call_command("seed", stdout=output)
        return output.getvalue()

    def test_seed_preserves_existing_and_deleted_records(self):
        Type.objects.create(category="income", name="salary")
        Tag.objects.create(name="needs", color="danger")
        directory = Path(__file__).resolve().parents[2] / "docker/postgres/seed"

        self.run_seed(directory)

        self.assertEqual(
            set(Type.objects.values_list("category", "name")),
            {
                ("income", "salary"),
                ("expense", "Groceries"),
                ("savings", "Emergency Fund"),
                ("investments", "Stocks"),
            },
        )
        self.assertEqual(Tag.objects.get(name="needs").color, "danger")
        self.assertTrue(Tag.objects.filter(name="wants").exists())

        Type.objects.get(name="Groceries").delete()
        Tag.objects.get(name="wants").delete()
        self.run_seed(directory)

        self.assertFalse(Type.objects.filter(name="Groceries").exists())
        self.assertFalse(Tag.objects.filter(name="wants").exists())
        self.assertEqual(SeedFile.objects.count(), 2)

    def test_failed_file_rolls_back_and_can_be_retried(self):
        with TemporaryDirectory() as directory:
            seed_file = Path(directory) / "001_test.sql"
            seed_file.write_text(
                "INSERT INTO tags_tag (name, color, created_at, updated_at) "
                "VALUES ('test-tag', 'primary', now(), now()); SELECT 1 / 0;",
                encoding="utf-8",
            )

            with self.assertRaises(DatabaseError):
                self.run_seed(directory)

            self.assertFalse(Tag.objects.filter(name="test-tag").exists())
            self.assertFalse(SeedFile.objects.filter(name=seed_file.name).exists())

            seed_file.write_text(
                "INSERT INTO tags_tag (name, color, created_at, updated_at) "
                "VALUES ('test-tag', 'primary', now(), now());",
                encoding="utf-8",
            )
            self.run_seed(directory)

            self.assertTrue(Tag.objects.filter(name="test-tag").exists())
            self.assertTrue(SeedFile.objects.filter(name=seed_file.name).exists())

    def test_seed_requires_sql_files(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesMessage(CommandError, "No SQL seed files found"):
                self.run_seed(directory)