from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Profile, User

PASSWORD = "a long and unusual passphrase"


class UserAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin@example.com", PASSWORD)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_admin_login_with_email(self):
        self.client.logout()

        response = self.client.post(
            reverse("admin:login"),
            {
                "username": "ADMIN@example.com",
                "password": PASSWORD,
                "next": reverse("admin:index"),
            },
        )

        self.assertRedirects(response, reverse("admin:index"))

    def test_create_user_and_view_profile_inline(self):
        response = self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "New.User@Example.com",
                "usable_password": "true",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        user = User.objects.get(email="new.user@example.com")
        self.assertRedirects(
            response, reverse("admin:accounts_user_change", args=[user.pk])
        )
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertContains(self.client.get(response.url), 'name="profile-0-display_name"')

    def test_edit_profile_inline(self):
        user = User.objects.create_user("member@example.com", PASSWORD)

        response = self.client.post(
            reverse("admin:accounts_user_change", args=[user.pk]),
            {
                "email": user.email,
                "is_active": "on",
                "date_joined_0": "2026-01-01",
                "date_joined_1": "12:00:00",
                "profile-TOTAL_FORMS": "1",
                "profile-INITIAL_FORMS": "1",
                "profile-MIN_NUM_FORMS": "0",
                "profile-MAX_NUM_FORMS": "1",
                "profile-0-user": str(user.pk),
                "profile-0-display_name": "Budget member",
            },
        )

        self.assertRedirects(response, reverse("admin:accounts_user_changelist"))
        user.refresh_from_db(from_queryset=None)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(Profile.objects.get(user=user).display_name, "Budget member")

    def test_add_user_rejects_weak_password(self):
        response = self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "member@example.com",
                "usable_password": "true",
                "password1": "short",
                "password2": "short",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="member@example.com").exists())
        self.assertIn("password2", response.context["adminform"].form.errors)

    def test_add_user_rejects_case_insensitive_duplicate(self):
        User.objects.create_user("member@example.com", PASSWORD)

        response = self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "MEMBER@example.com",
                "usable_password": "true",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["adminform"].form,
            "email",
            "A user with this email already exists.",
        )

    def test_search_users_by_email(self):
        user = User.objects.create_user("member@example.com", PASSWORD)
        User.objects.create_user("another@example.com", PASSWORD)

        response = self.client.get(
            reverse("admin:accounts_user_changelist"), {"q": "member"}
        )

        self.assertEqual(list(response.context["cl"].queryset), [user])
