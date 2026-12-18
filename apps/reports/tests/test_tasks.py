import csv
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from celery.exceptions import SoftTimeLimitExceeded
from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.models import User
from apps.categories.models import Type
from apps.reports.choices import ExportStatus
from apps.reports.constants import EXPORT_TTL
from apps.reports.models import Export
from apps.reports.tasks import (
    EXPORT_FAILED_ERROR,
    EXPORT_TIMEOUT_ERROR,
    delete_expired_exports,
    export_transactions,
)
from apps.reports.tests.helpers import ExportStorageTestCase
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class ExportTaskTests(ExportStorageTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("export@example.com")
        self.other = User.objects.create_user("other@example.com")
        self.today = timezone.localdate()
        expense = Type.objects.get(owner=self.user, category="expense")
        income = Type.objects.get(owner=self.user, category="income")
        for kind, amount, description in (
            (expense, "10.00", "Market"),
            (expense, "4.50", "=1+1"),
            (income, "100.00", "Salary"),
        ):
            Transaction.objects.create(
                owner=self.user, type=kind, amount=Decimal(amount),
                description=description, date=self.today,
            )
        foreign_type = Type.objects.get(owner=self.other, category="expense")
        foreign = Transaction.objects.create(
            owner=self.other, type=foreign_type, amount=Decimal("999.00"), date=self.today,
            description="Foreign",
        )
        foreign_tag = Tag.objects.filter(owner=self.other).first()
        assert foreign_tag is not None
        self.foreign_tag = foreign_tag
        foreign.tags.add(foreign_tag)

    def run_export(self, filters):
        export = Export.objects.create(owner=self.user, filters=filters)
        export_transactions(str(export.pk))
        export.refresh_from_db()
        return export

    def read_rows(self, export):
        with export.file.open("rb") as file:
            return list(csv.DictReader(StringIO(file.read().decode())))

    def test_filters_and_row_count(self):
        before = timezone.now()
        export = self.run_export({"category": "expense", "sort": "amount"})

        self.assertEqual(export.status, ExportStatus.READY)
        self.assertEqual(export.row_count, 2)
        self.assertEqual(export.file.name, f"{export.pk}.csv")
        assert export.finished_at is not None
        self.assertGreaterEqual(export.finished_at, before)
        self.assertEqual(export.expires_at, export.finished_at + EXPORT_TTL)
        rows = self.read_rows(export)
        self.assertEqual([row["amount"] for row in rows], ["4.50", "10.00"])
        self.assertEqual({row["category"] for row in rows}, {"Expense"})

    def test_formulas_are_escaped(self):
        export = self.run_export({"q": "=1"})

        self.assertEqual([row["description"] for row in self.read_rows(export)], ["'=1+1"])

    def test_another_users_tag_is_ignored_and_never_exported(self):
        export = self.run_export({"tag": self.foreign_tag.pk})

        self.assertEqual(export.status, ExportStatus.READY)
        self.assertEqual(export.row_count, 3)
        self.assertNotIn("Foreign", {row["description"] for row in self.read_rows(export)})

    def test_second_run_changes_nothing(self):
        export = self.run_export({})
        finished_at = export.finished_at

        with patch("apps.reports.tasks.write_transactions_csv") as writer:
            export_transactions(str(export.pk))

        writer.assert_not_called()
        export.refresh_from_db()
        self.assertEqual(export.finished_at, finished_at)
        self.assertEqual(export.row_count, 3)

    def test_rerun_after_a_crash_replaces_the_partial_file(self):
        export = Export.objects.create(owner=self.user, status=ExportStatus.RUNNING)
        export.file.save(f"{export.pk}.csv", ContentFile(b"partial"), save=False)

        export_transactions(str(export.pk))

        export.refresh_from_db()
        self.assertEqual(export.status, ExportStatus.READY)
        self.assertEqual(export.file.name, f"{export.pk}.csv")
        self.assertEqual(len(self.read_rows(export)), 3)

    def test_failure_marks_the_export_failed(self):
        for error, message in (
            (RuntimeError("boom"), EXPORT_FAILED_ERROR),
            (SoftTimeLimitExceeded(), EXPORT_TIMEOUT_ERROR),
        ):
            with self.subTest(error=type(error).__name__):
                with patch("apps.reports.tasks.write_transactions_csv", side_effect=error):
                    with self.assertLogs("apps.reports.tasks", "ERROR"):
                        export = self.run_export({})

                self.assertEqual(export.status, ExportStatus.FAILED)
                self.assertEqual(export.error, message)
                self.assertIsNotNone(export.expires_at)
                self.assertEqual(export.file.name, "")

    def test_deleted_export_is_skipped(self):
        export = Export.objects.create(owner=self.user)
        export_id = str(export.pk)
        export.delete()

        export_transactions(export_id)

        self.assertFalse(Export.objects.exists())


class DeleteExpiredExportsTests(ExportStorageTestCase):
    def test_deletes_only_finished_exports_past_expiry_with_their_files(self):
        user = User.objects.create_user("expiry@example.com")
        past = timezone.now() - timedelta(minutes=1)
        future = timezone.now() + timedelta(days=1)
        expired = Export.objects.create(owner=user, status=ExportStatus.READY, expires_at=past)
        expired.file.save("x.csv", ContentFile(b"date\n"))
        failed = Export.objects.create(owner=user, status=ExportStatus.FAILED, expires_at=past)
        kept = [
            Export.objects.create(owner=user, status=ExportStatus.READY, expires_at=future),
            Export.objects.create(owner=user, status=ExportStatus.PENDING),
            Export.objects.create(owner=user, status=ExportStatus.RUNNING, expires_at=past),
        ]

        with self.captureOnCommitCallbacks(execute=True):  # pyright: ignore[reportAttributeAccessIssue]
            deleted = delete_expired_exports()

        self.assertEqual(deleted, 2)
        self.assertFalse(Export.objects.filter(pk__in=[expired.pk, failed.pk]).exists())
        self.assertEqual(Export.objects.count(), len(kept))
        self.assertFalse(self.export_storage.exists(expired.file.name))
