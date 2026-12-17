from pathlib import PurePosixPath
from uuid import UUID

from django.test import TestCase

from apps.accounts.utils import avatar_upload_to


class AvatarUploadPathTests(TestCase):
    def test_avatar_upload_path_uses_a_random_filename(self):
        first = PurePosixPath(avatar_upload_to(None, "picture.PNG"))
        second = PurePosixPath(avatar_upload_to(None, "picture.PNG"))

        self.assertEqual(first.parent.as_posix(), "avatars")
        self.assertEqual(first.suffix, ".png")
        self.assertEqual(UUID(first.stem).version, 4)
        self.assertNotEqual(first, second)
