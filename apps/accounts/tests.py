from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User

PASSWORD = "a long and unusual passphrase"


class UserManagerTests(TestCase):
    def test_create_user_normalizes_email_and_hashes_password(self):
        user = User.objects.create_user(" Ivan@Example.COM ", PASSWORD)

        self.assertEqual(user.email, "ivan@example.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_create_user_requires_email(self):
        with self.assertRaisesMessage(ValueError, "Users must have an email address."):
            User.objects.create_user(" ", PASSWORD)

    def test_create_user_without_password_has_unusable_password(self):
        user = User.objects.create_user("ivan@example.com")

        self.assertFalse(user.has_usable_password())

    def test_create_superuser_sets_required_flags(self):
        user = User.objects.create_superuser("admin@example.com", PASSWORD)

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_create_superuser_rejects_invalid_flags(self):
        with self.assertRaisesMessage(ValueError, "is_staff=True"):
            User.objects.create_superuser("admin@example.com", PASSWORD, is_staff=False)
        with self.assertRaisesMessage(ValueError, "is_superuser=True"):
            User.objects.create_superuser(
                "admin@example.com", PASSWORD, is_superuser=False
            )

    def test_natural_key_lookup_ignores_email_case(self):
        user = User.objects.create_user("ivan@example.com", PASSWORD)

        self.assertEqual(User.objects.get_by_natural_key("IVAN@EXAMPLE.COM"), user)
        self.assertEqual(
            User.objects.get_by_natural_key(username="IVAN@EXAMPLE.COM"), user
        )


class UserModelTests(TestCase):
    def test_email_is_unique_ignoring_case(self):
        User.objects.create_user("ivan@example.com", PASSWORD)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create(email="IVAN@example.com")

    def test_clean_lowercases_email(self):
        user = User(email="Ivan@Example.com")

        user.clean()

        self.assertEqual(user.email, "ivan@example.com")
