from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User

PASSWORD = "a long and unusual passphrase"


class PasswordSecurityTests(TestCase):
    def test_password_is_hashed_with_argon2id(self):
        user = User.objects.create_user("ivan@example.com", PASSWORD)

        self.assertTrue(user.password.startswith("argon2$argon2id$"))
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.check_password("incorrect password"))

    def test_existing_pbkdf2_password_is_upgraded_on_login(self):
        user = User.objects.create(email="ivan@example.com")
        user.password = make_password(PASSWORD, hasher="pbkdf2_sha256")
        user.save(update_fields=["password"])

        self.assertTrue(user.check_password(PASSWORD))
        user.refresh_from_db(from_queryset=None)
        self.assertTrue(user.password.startswith("argon2$argon2id$"))

    def test_password_validators_reject_weak_passwords(self):
        user = User(email="extraordinary@example.com")
        cases = [
            ("short password", "password_too_short"),
            ("12345678901234567890", "password_too_common"),
            ("830427951683204", "password_entirely_numeric"),
            ("extraordinary@example.com", "password_too_similar"),
        ]
        for password, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(ValidationError) as error:
                    validate_password(password, user)
                self.assertIn(code, [item.code for item in error.exception.error_list])

    def test_fifteen_character_passphrase_is_accepted(self):
        validate_password("a unique phrase", User(email="ivan@example.com"))
