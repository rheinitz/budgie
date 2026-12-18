from datetime import date
from urllib.parse import urlencode

from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import Role
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class PublicAndPrivatePageTests(TestCase):
    def test_public_pages_and_theme_are_accessible(self):
        for name in (
            "common:home",
            "common:about",
            "accounts:login",
            "accounts:register",
            "accounts:password_reset",
            "accounts:password_reset_done",
            "accounts:password_reset_complete",
        ):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        response = self.client.get(reverse("common:theme", args=["light"]))
        self.assertRedirects(response, reverse("common:home"))
        self.assertEqual(response.cookies["theme"].value, "light")
        self.assertEqual(self.client.get(reverse("admin:login")).status_code, 200)
        self.assertEqual(self.client.get("/no-such-page/").status_code, 404)

    def test_budget_urls_redirect_anonymous_users_to_login(self):
        routes = [
            ("types:list", ()),
            ("types:add", ()),
            ("types:detail", (1,)),
            ("types:edit", (1,)),
            ("types:delete", (1,)),
            ("tags:list", ()),
            ("tags:add", ()),
            ("tags:detail", (1,)),
            ("tags:edit", (1,)),
            ("tags:delete", (1,)),
            ("transactions:list", ()),
            ("transactions:current", ()),
            ("transactions:add", ()),
            ("transactions:month", (2026, 1)),
            ("transactions:detail", (1,)),
            ("transactions:edit", (1,)),
            ("transactions:delete", (1,)),
        ]
        for name, args in routes:
            with self.subTest(page=name):
                path = reverse(name, args=args)
                response = self.client.get(path)
                login_url = f'{reverse("accounts:login")}?{urlencode({"next": path})}'
                self.assertRedirects(response, login_url, fetch_redirect_response=False)

    def test_anonymous_post_with_csrf_token_redirects_to_login(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("accounts:login"))
        csrf_token = client.cookies["csrftoken"].value
        routes = (
            ("types:add", ()),
            ("types:edit", (1,)),
            ("types:delete", (1,)),
            ("tags:add", ()),
            ("tags:edit", (1,)),
            ("tags:delete", (1,)),
            ("transactions:add", ()),
            ("transactions:edit", (1,)),
            ("transactions:delete", (1,)),
        )
        for name, args in routes:
            with self.subTest(page=name):
                path = reverse(name, args=args)
                response = client.post(path, {"csrfmiddlewaretoken": csrf_token})
                login_url = f'{reverse("accounts:login")}?{urlencode({"next": path})}'
                self.assertRedirects(response, login_url, fetch_redirect_response=False)

    def test_login_returns_to_requested_url_with_query_string(self):
        password = "a long and unusual passphrase"
        User.objects.create_user("member@example.com", password)
        path = f'{reverse("transactions:list")}?q=groceries'

        response = self.client.get(path)

        login_url = f'{reverse("accounts:login")}?{urlencode({"next": path})}'
        self.assertRedirects(response, login_url, fetch_redirect_response=False)
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "member@example.com", "password": password, "next": path},
        )
        self.assertRedirects(response, path)

    def test_anonymous_home_hides_private_links(self):
        response = self.client.get(reverse("common:home"))

        for name in (
            "transactions:list",
            "transactions:current",
            "transactions:add",
            "types:list",
            "tags:list",
        ):
            with self.subTest(page=name):
                self.assertNotContains(response, f'href="{reverse(name)}"')
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'href="{reverse("common:about")}"', count=1)
        self.assertContains(response, "Create types.")

    def test_signed_in_user_can_access_budget_pages_and_links(self):
        user = User.objects.create_user("member@example.com")
        self.client.force_login(user)

        for name in (
            "transactions:list",
            "transactions:add",
            "types:list",
            "types:add",
            "tags:list",
            "tags:add",
        ):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        response = self.client.get(reverse("common:home"))
        self.assertContains(response, f'href="{reverse("common:about")}"', count=1)
        for name in ("transactions:list", "transactions:add", "types:list", "tags:list"):
            with self.subTest(link=name):
                self.assertContains(response, f'href="{reverse(name)}"')


class BudgetPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("reader@example.com")
        cls.budget_type = Type.objects.get(owner=cls.user, name="Groceries")
        cls.tag = Tag.objects.get(owner=cls.user, name="needs")
        cls.transaction = Transaction.objects.create(
            owner=cls.user,
            type=cls.budget_type,
            amount="123.45",
            description="Private transaction",
            date=date.today(),
        )
        cls.transaction.tags.add(cls.tag)

    def use_role(self, role):
        self.user.groups.set([Group.objects.get(name=role)])
        self.client.force_login(self.user)

    def budget_routes(self):
        today = date.today()
        return [
            ("types:list", (), "view"),
            ("types:add", (), "add"),
            ("types:detail", (self.budget_type.pk,), "view"),
            ("types:edit", (self.budget_type.pk,), "change"),
            ("types:delete", (self.budget_type.pk,), "delete"),
            ("tags:list", (), "view"),
            ("tags:add", (), "add"),
            ("tags:detail", (self.tag.pk,), "view"),
            ("tags:edit", (self.tag.pk,), "change"),
            ("tags:delete", (self.tag.pk,), "delete"),
            ("transactions:list", (), "view"),
            ("transactions:current", (), "view"),
            ("transactions:month", (today.year, today.month), "view"),
            ("transactions:add", (), "add"),
            ("transactions:detail", (self.transaction.pk,), "view"),
            ("transactions:edit", (self.transaction.pk,), "change"),
            ("transactions:delete", (self.transaction.pk,), "delete"),
        ]

    def test_read_only_and_auditor_can_browse_but_not_modify(self):
        for role in (Role.READ_ONLY_MEMBERS, Role.AUDITORS):
            self.use_role(role)
            for name, args, action in self.budget_routes():
                with self.subTest(role=role, page=name):
                    url = reverse(name, args=args)
                    response = self.client.get(url)
                    expected = (200, 302) if action == "view" else (403,)
                    self.assertIn(response.status_code, expected)
                    if action != "view":
                        self.assertEqual(self.client.post(url).status_code, 403)

            for page, args in (
                ("common:home", ()),
                ("types:list", ()),
                ("types:detail", (self.budget_type.pk,)),
                ("tags:list", ()),
                ("tags:detail", (self.tag.pk,)),
                ("transactions:detail", (self.transaction.pk,)),
            ):
                response = self.client.get(reverse(page, args=args))
                for name, route_args, action in self.budget_routes():
                    if action != "view":
                        with self.subTest(role=role, page=page, link=name):
                            self.assertNotContains(
                                response, f'href="{reverse(name, args=route_args)}'
                            )

    @override_settings(DEBUG=False)
    def test_support_cannot_access_budget_and_has_no_budget_links(self):
        self.use_role(Role.SUPPORT)
        for name, args, action in self.budget_routes():
            with self.subTest(page=name):
                url = reverse(name, args=args)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)
                self.assertContains(response, "Permission denied", status_code=403)
                if action != "view":
                    self.assertEqual(self.client.post(url).status_code, 403)

        home = self.client.get(reverse("common:home"))
        for name, args, _ in self.budget_routes():
            with self.subTest(link=name):
                self.assertNotContains(home, f'href="{reverse(name, args=args)}')

    def test_type_and_tag_pages_do_not_expose_transactions_without_permission(self):
        self.user.groups.clear()
        self.user.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label__in=["categories", "tags"],
                codename__in=["view_type", "view_tag"],
            )
        )
        self.client.force_login(self.user)
        for name, args in (
            ("types:list", ()),
            ("types:detail", (self.budget_type.pk,)),
            ("tags:list", ()),
            ("tags:detail", (self.tag.pk,)),
        ):
            with self.subTest(page=name):
                response = self.client.get(reverse(name, args=args))
                self.assertNotContains(response, "Private transaction")
                self.assertNotContains(response, "123.45")
                self.assertNotContains(response, "1 transaction")

    def test_member_without_type_or_tag_add_permission_sees_no_add_links(self):
        self.user.groups.clear()
        self.user.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="transactions",
                codename="add_transaction",
            )
        )
        Type.objects.filter(owner=self.user).exclude(pk=self.budget_type.pk).delete()
        self.client.force_login(self.user)
        response = self.client.get(reverse("transactions:add"))
        self.assertNotContains(response, f'href="{reverse("tags:add")}"')
        self.transaction.delete()
        self.budget_type.delete()
        response = self.client.get(reverse("transactions:add"))
        self.assertNotContains(response, f'href="{reverse("types:add")}"')

    def test_read_only_empty_tags_has_no_add_action(self):
        self.use_role(Role.READ_ONLY_MEMBERS)
        Tag.objects.filter(owner=self.user).delete()

        response = self.client.get(reverse("tags:list"))

        self.assertContains(response, "No tags yet.")
        self.assertNotContains(response, f'href="{reverse("tags:add")}"')

    def test_support_login_defaults_to_home(self):
        self.user.set_password("a long and unusual passphrase")
        self.user.save()
        self.user.groups.set([Group.objects.get(name=Role.SUPPORT)])

        response = self.client.post(
            reverse("accounts:login"),
            {"username": self.user.email, "password": "a long and unusual passphrase"},
        )

        self.assertRedirects(response, reverse("common:home"))
