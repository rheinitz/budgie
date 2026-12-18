from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import TestCase

from apps.reports.storage import get_export_storage


class ExportStorageTestCase(TestCase):
    """Write export files to a temporary directory instead of the private volume."""

    def setUp(self):
        super().setUp()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # The same instance the Export.file field uses.
        self.export_storage = get_export_storage()
        patcher = patch.object(self.export_storage, "location", directory.name)
        patcher.start()
        self.addCleanup(patcher.stop)
