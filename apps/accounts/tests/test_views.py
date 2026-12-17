from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.models import Profile, User

PASSWORD = "a long and unusual passphrase"


class LoginLogoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("member@example.com", PASSWORD)

    def test_login_page_has_email_field_and_guest_navigation(self):
        response = self.client.get(reverse("accounts:login"))

        self.assertContains(
            response, '<label class="form-label" for="id_username">Email</label>'
        )
        self.assertContains(response, reverse("accounts:login"))
        self.assertNotContains(response, reverse("accounts:logout"))

    def test_login_is_case_insensitive(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "MEMBER@example.com", "password": PASSWORD},
        )

        self.assertRedirects(
            response, reverse("transactions:current"), fetch_redirect_response=False
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_invalid_credentials_do_not_log_in(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": self.user.email, "password": "incorrect"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_preserves_a_safe_next_url(self):
        login = reverse("accounts:login")
        destination = reverse("tags:list")

        self.assertContains(
            self.client.get(login, {"next": destination}),
            f'name="next" value="{destination}"',
        )
        response = self.client.post(
            login,
            {"username": self.user.email, "password": PASSWORD, "next": destination},
        )

        self.assertRedirects(response, destination)

    def test_login_rejects_an_external_next_url(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": self.user.email,
                "password": PASSWORD,
                "next": "https://example.com/",
            },
        )

        self.assertRedirects(
            response, reverse("transactions:current"), fetch_redirect_response=False
        )

    def test_authenticated_user_is_redirected_from_login(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:login"))

        self.assertRedirects(
            response, reverse("transactions:current"), fetch_redirect_response=False
        )

    def test_logout_requires_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        logout = reverse("accounts:logout")

        self.assertEqual(client.get(logout).status_code, 405)
        self.assertEqual(client.post(logout).status_code, 403)
        client.get(reverse("common:home"))
        response = client.post(
            logout, {"csrfmiddlewaretoken": client.cookies["csrftoken"].value}
        )

        self.assertRedirects(response, reverse("common:home"))
        self.assertNotIn("_auth_user_id", client.session)

    def test_user_menu_shows_profile_and_staff_link_only_for_staff(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("common:home"))

        self.assertContains(response, self.user.email)
        self.assertContains(response, ">M</span>", html=False)
        self.assertContains(response, reverse("accounts:logout"))
        self.assertNotContains(response, reverse("admin:index"))

        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.assertContains(
            self.client.get(reverse("common:home")), reverse("admin:index")
        )

    def test_user_menu_displays_profile_avatar(self):
        Profile.objects.filter(user=self.user).update(avatar="avatars/example.png")
        self.client.force_login(self.user)

        response = self.client.get(reverse("common:home"))

        self.assertContains(response, 'src="/media/avatars/example.png"')
