from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import Profile, User


class UserModelTests(TestCase):
    def test_email_is_unique_ignoring_case(self):
        User.objects.create_user("ivan@example.com", "a long and unusual passphrase")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create(email="IVAN@example.com")

    def test_clean_lowercases_email(self):
        user = User(email="Ivan@Example.com")

        user.clean()

        self.assertEqual(user.email, "ivan@example.com")


class ProfileModelTests(TestCase):
    def test_name_and_initials_use_display_name_or_email(self):
        user = User.objects.create_user("ivan@example.com")
        profile = Profile.objects.get(user=user)

        self.assertEqual(profile.name, "ivan")
        self.assertEqual(profile.initials, "I")

        profile.display_name = "  Alex B. Carter  "
        self.assertEqual(profile.name, "Alex B. Carter")
        self.assertEqual(profile.initials, "AC")

        profile.display_name = "   "
        self.assertEqual(profile.name, "ivan")
