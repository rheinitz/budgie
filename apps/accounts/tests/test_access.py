from urllib.parse import urlencode

from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import User


class PublicAndPrivatePageTests(TestCase):
    def test_public_pages_and_theme_are_accessible(self):
        for name in ("common:home", "common:about", "accounts:login", "accounts:register"):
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
