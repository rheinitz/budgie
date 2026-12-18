from django.core.files.base import ContentFile

from apps.accounts.models import User
from apps.reports.choices import ExportStatus
from apps.reports.models import Export
from apps.reports.tests.helpers import ExportStorageTestCase


class ExportModelTests(ExportStorageTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("export@example.com")

    def test_defaults(self):
        export = Export.objects.create(owner=self.user)

        self.assertEqual(export.status, ExportStatus.PENDING)
        self.assertEqual(export.filters, {})
        self.assertEqual(export.file.name, "")
        self.assertIsNone(export.row_count)
        self.assertTrue(export.is_active)
        self.assertFalse(export.is_ready)
        self.assertEqual(export.get_absolute_url(), f"/reports/exports/{export.pk}/")
        self.assertEqual(
            export.download_filename,
            f"budgie-transactions-{export.created_at:%Y-%m-%d}.csv",
        )

    def test_file_is_named_after_the_export_and_has_no_url(self):
        export = Export.objects.create(owner=self.user)
        export.file.save("anything.csv", ContentFile(b"date\n"))

        self.assertEqual(export.file.name, f"{export.pk}.csv")
        self.assertTrue(self.export_storage.exists(export.file.name))
        with self.assertRaises(ValueError):
            export.file.url

    def test_file_is_removed_only_after_commit(self):
        export = Export.objects.create(owner=self.user)
        export.file.save("export.csv", ContentFile(b"date\n"))
        name = export.file.name

        with self.captureOnCommitCallbacks(execute=True):  # pyright: ignore[reportAttributeAccessIssue]
            export.delete()
            self.assertTrue(self.export_storage.exists(name))

        self.assertFalse(self.export_storage.exists(name))

    def test_deleting_the_user_removes_exports_and_files(self):
        export = Export.objects.create(owner=self.user)
        export.file.save("export.csv", ContentFile(b"date\n"))
        name = export.file.name

        with self.captureOnCommitCallbacks(execute=True):  # pyright: ignore[reportAttributeAccessIssue]
            self.user.delete()

        self.assertFalse(Export.objects.exists())
        self.assertFalse(self.export_storage.exists(name))
