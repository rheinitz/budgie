from django.test import TestCase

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
