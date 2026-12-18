import os
import time
from tempfile import TemporaryDirectory

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings

from apps.accounts.models import Profile, User
from apps.accounts.tasks import delete_orphaned_avatars

TWO_DAYS = 2 * 24 * 60 * 60


class DeleteOrphanedAvatarsTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings_override = override_settings(MEDIA_ROOT=directory.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def save(self, name: str, age_seconds: int = 0) -> str:
        name = default_storage.save(name, ContentFile(b"image"))
        if age_seconds:
            old = time.time() - age_seconds
            os.utime(default_storage.path(name), (old, old))
        return name

    def test_without_an_avatar_directory_nothing_happens(self):
        self.assertEqual(delete_orphaned_avatars(), 0)

    def test_deletes_old_unreferenced_files_only(self):
        user = User.objects.create_user("avatar@example.com")
        referenced = self.save("avatars/referenced.png", age_seconds=TWO_DAYS)
        Profile.objects.filter(user=user).update(avatar=referenced)
        orphan = self.save("avatars/orphan.png", age_seconds=TWO_DAYS)
        # An upload whose transaction may not have committed yet.
        recent = self.save("avatars/recent.png")

        self.assertEqual(delete_orphaned_avatars(), 1)

        self.assertFalse(default_storage.exists(orphan))
        self.assertTrue(default_storage.exists(referenced))
        self.assertTrue(default_storage.exists(recent))
