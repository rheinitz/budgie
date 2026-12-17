from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User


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
