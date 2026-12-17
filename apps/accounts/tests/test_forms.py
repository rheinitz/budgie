from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from apps.accounts.forms import ProfileForm, RegisterForm
from apps.accounts.models import User
from apps.accounts.validators import MAX_AVATAR_SIZE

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


class ProfileAvatarFormTests(TestCase):
    def image_upload(self, name, image_format, size=None):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image_bytes, format=image_format)
        content = image_bytes.getvalue()
        if size is not None:
            content += b"\0" * (size - len(content))
        return SimpleUploadedFile(name, content)

    def test_accepts_supported_image_formats_and_size_limit(self):
        cases = [
            ("avatar.jpg", "JPEG", None),
            ("avatar.jpeg", "JPEG", None),
            ("avatar.png", "PNG", MAX_AVATAR_SIZE),
            ("avatar.webp", "WEBP", None),
        ]
        for name, image_format, size in cases:
            with self.subTest(name=name):
                form = ProfileForm(
                    {"display_name": ""},
                    {"avatar": self.image_upload(name, image_format, size)},
                )
                self.assertTrue(form.is_valid(), form.errors)

    def test_rejects_invalid_images_formats_extensions_and_size(self):
        cases = [
            SimpleUploadedFile("avatar.png", b"not an image"),
            self.image_upload("avatar.gif", "GIF"),
            self.image_upload("avatar.png", "JPEG"),
            self.image_upload("avatar.png", "PNG", MAX_AVATAR_SIZE + 1),
        ]
        for upload in cases:
            with self.subTest(name=upload.name, size=upload.size):
                form = ProfileForm({"display_name": ""}, {"avatar": upload})
                self.assertFalse(form.is_valid())
                self.assertIn("avatar", form.errors)
