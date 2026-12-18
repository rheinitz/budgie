from tempfile import TemporaryDirectory

from django.core.files.base import ContentFile
from django.db import transaction
from django.test import TestCase, TransactionTestCase, override_settings

from apps.accounts.models import Profile, User


class ProfileSignalTests(TestCase):
    def test_user_and_superuser_get_one_profile(self):
        user = User.objects.create_user("member@example.com")
        admin = User.objects.create_superuser("admin@example.com", "password")

        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertTrue(Profile.objects.filter(user=admin).exists())

        user.save()
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)

    def test_raw_save_does_not_create_a_profile(self):
        user = User(email="fixture@example.com")
        user.set_unusable_password()
        user.save_base(raw=True)

        self.assertFalse(Profile.objects.filter(user=user).exists())


class AvatarCleanupTests(TransactionTestCase):
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user("avatar@example.com")
        self.profile = Profile.objects.get(user=self.user)
        self.profile.avatar.save("old.png", ContentFile(b"old"))
        self.old_name = self.profile.avatar.name
        self.storage = self.profile.avatar.storage

    def test_replacing_and_clearing_delete_old_files_after_commit(self):
        with transaction.atomic():
            self.profile.avatar.save("new.png", ContentFile(b"new"))
            new_name = self.profile.avatar.name
            self.assertTrue(self.storage.exists(self.old_name))

        self.assertFalse(self.storage.exists(self.old_name))
        self.assertTrue(self.storage.exists(new_name))

        with transaction.atomic():
            self.profile.avatar = ""  # pyright: ignore[reportAttributeAccessIssue]
            self.profile.save()
            self.assertTrue(self.storage.exists(new_name))

        self.assertFalse(self.storage.exists(new_name))

    def test_user_deletion_cleans_up_avatar_after_commit(self):
        with transaction.atomic():
            self.user.delete()
            self.assertTrue(self.storage.exists(self.old_name))

        self.assertFalse(self.storage.exists(self.old_name))

    def test_rollback_keeps_previous_avatar(self):
        with self.assertRaisesMessage(ValueError, "rollback"):
            with transaction.atomic():
                self.profile.avatar = ""  # pyright: ignore[reportAttributeAccessIssue]
                self.profile.save()
                raise ValueError("rollback")

        self.assertTrue(self.storage.exists(self.old_name))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.avatar.name, self.old_name)

    def test_saves_without_avatar_change_do_not_delete_file(self):
        self.profile.display_name = "Updated"
        self.profile.save()
        self.profile.avatar = "avatars/not-saved.png"  # pyright: ignore[reportAttributeAccessIssue]
        self.profile.save(update_fields=["display_name"])

        self.assertTrue(self.storage.exists(self.old_name))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.avatar.name, self.old_name)

    def test_raw_save_does_not_delete_previous_avatar(self):
        self.profile.avatar = ""  # pyright: ignore[reportAttributeAccessIssue]
        self.profile.save_base(raw=True)

        self.assertTrue(self.storage.exists(self.old_name))
