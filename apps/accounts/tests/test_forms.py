from django.test import TestCase

from apps.accounts.forms import RegisterForm
from apps.accounts.models import User

PASSWORD = "a long and unusual passphrase"


class RegisterFormTests(TestCase):
    def test_rejects_case_insensitive_duplicate_email(self):
        User.objects.create_user("member@example.com", PASSWORD)
        form = RegisterForm(
            {
                "email": "MEMBER@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_rejects_mismatched_and_weak_passwords(self):
        cases = [
            (PASSWORD, "different and unusual passphrase"),
            ("short", "short"),
        ]
        for password1, password2 in cases:
            with self.subTest(password1=password1, password2=password2):
                form = RegisterForm(
                    {
                        "email": "member@example.com",
                        "password1": password1,
                        "password2": password2,
                    }
                )
                self.assertFalse(form.is_valid())
                self.assertIn("password2", form.errors)
