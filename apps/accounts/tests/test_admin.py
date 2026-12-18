from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Profile, User
from apps.accounts.roles import Role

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

    def test_superuser_can_open_password_change(self):
        user = User.objects.create_user("member@example.com", PASSWORD)
        url = reverse("admin:auth_user_password_change", args=[user.pk])

        self.assertEqual(self.client.get(url).status_code, 200)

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
        self.assertContains(
            self.client.get(reverse("admin:accounts_user_change", args=[user.pk])),
            'name="profile-0-display_name"',
        )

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
        self.assertEqual(
            list(response.context["adminform"].form.errors["email"]),
            ["A user with this email already exists."],
        )

    def test_search_users_by_email(self):
        user = User.objects.create_user("member@example.com", PASSWORD)
        User.objects.create_user("another@example.com", PASSWORD)

        response = self.client.get(
            reverse("admin:accounts_user_changelist"), {"q": "member"}
        )

        self.assertEqual(list(response.context["cl"].queryset), [user])


class StaffAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.support = User.objects.create_user("support@example.com", is_staff=True)
        cls.support.groups.add(Group.objects.get(name=Role.SUPPORT))
        cls.auditor = User.objects.create_user("auditor@example.com", is_staff=True)
        cls.auditor.groups.add(Group.objects.get(name=Role.AUDITORS))
        cls.target = User.objects.create_user("target@example.com", PASSWORD)
        profile = Profile.objects.get(user=cls.target)
        profile.display_name = "Target profile"
        profile.save()

    def test_support_can_only_change_active_status(self):
        self.client.force_login(self.support)
        url = reverse("admin:accounts_user_change", args=[self.target.pk])
        page = self.client.get(url)

        self.assertContains(page, "Target profile")
        for field in (
            "groups",
            "user_permissions",
            "is_staff",
            "is_superuser",
            "password",
        ):
            self.assertNotContains(page, f'name="{field}"')

        response = self.client.post(
            url,
            {
                "email": "changed@example.com",
                "is_staff": "on",
                "is_superuser": "on",
                "groups": [Group.objects.get(name=Role.SUPPORT).pk],
                "password": "forged",
                "profile-0-display_name": "Forged profile",
                "profile-TOTAL_FORMS": "1",
                "profile-INITIAL_FORMS": "1",
                "profile-MIN_NUM_FORMS": "0",
                "profile-MAX_NUM_FORMS": "1",
            },
        )

        self.assertRedirects(response, reverse("admin:accounts_user_changelist"))
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_active)
        self.assertEqual(self.target.email, "target@example.com")
        self.assertFalse(self.target.is_staff)
        self.assertFalse(self.target.is_superuser)
        self.assertTrue(self.target.check_password(PASSWORD))
        self.assertFalse(self.target.groups.filter(name=Role.SUPPORT).exists())
        self.assertEqual(
            Profile.objects.get(user=self.target).display_name, "Target profile"
        )

    def test_support_cannot_change_password_or_access_budget(self):
        self.client.force_login(self.support)
        password_url = reverse(
            "admin:auth_user_password_change", args=[self.target.pk]
        )
        self.assertEqual(self.client.get(password_url).status_code, 403)
        self.assertEqual(self.client.post(password_url, {}).status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse("admin:transactions_transaction_changelist")
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("admin:accounts_user_add")).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                reverse("admin:accounts_user_delete", args=[self.target.pk])
            ).status_code,
            403,
        )

    def test_profile_inline_respects_change_permission(self):
        permission = Permission.objects.get(
            content_type__app_label="accounts", codename="change_profile"
        )
        self.support.user_permissions.add(permission)
        self.client.force_login(self.support)
        url = reverse("admin:accounts_user_change", args=[self.target.pk])
        page = self.client.get(url)

        self.assertContains(page, 'name="profile-0-display_name"')
        response = self.client.post(
            url,
            {
                "is_active": "on",
                "profile-TOTAL_FORMS": "1",
                "profile-INITIAL_FORMS": "1",
                "profile-MIN_NUM_FORMS": "0",
                "profile-MAX_NUM_FORMS": "1",
                "profile-0-user": self.target.pk,
                "profile-0-display_name": "Updated profile",
            },
        )
        self.assertRedirects(response, reverse("admin:accounts_user_changelist"))
        self.assertEqual(
            Profile.objects.get(user=self.target).display_name, "Updated profile"
        )

    def test_auditor_views_users_and_admin_logs_without_editing(self):
        self.client.force_login(self.auditor)
        url = reverse("admin:accounts_user_change", args=[self.target.pk])
        page = self.client.get(url)
        self.assertContains(page, "Target profile")
        self.assertNotContains(page, 'name="_save"')
        self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("admin:auth_group_changelist")).status_code, 200
        )
        self.assertEqual(
            self.client.get(reverse("admin:admin_logentry_changelist")).status_code,
            200,
        )
