from io import BytesIO
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, TransactionTestCase, modify_settings, override_settings
from django.urls import reverse
from PIL import Image

from apps.accounts.models import Profile, User
from apps.accounts.roles import Role
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction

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
        self.assertContains(response, reverse("accounts:password_reset"))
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


class RegistrationTests(TestCase):
    def test_register_creates_user_and_profile_and_logs_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "email": "New.Member@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
            follow=True,
        )

        user = User.objects.get(email="new.member@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.is_staff)
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertTrue(user.groups.filter(name=Role.MEMBERS).exists())
        self.assertEqual(Type.objects.filter(owner=user).count(), 4)
        self.assertEqual(Tag.objects.filter(owner=user).count(), 2)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertContains(response, "Welcome to Budgie!")
        self.assertEqual(response.redirect_chain[0][0], reverse("transactions:current"))

    def test_invalid_registration_does_not_create_user(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "email": "member@example.com",
                "password1": "short",
                "password2": "short",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(email="member@example.com").exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_authenticated_user_cannot_open_or_submit_registration(self):
        user = User.objects.create_user("member@example.com", PASSWORD)
        self.client.force_login(user)
        url = reverse("accounts:register")
        data = {
            "email": "other@example.com",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }

        for response in (self.client.get(url), self.client.post(url, data)):
            self.assertRedirects(
                response, reverse("transactions:current"), fetch_redirect_response=False
            )
        self.assertFalse(User.objects.filter(email="other@example.com").exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_registration_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            reverse("accounts:register"),
            {
                "email": "member@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="member@example.com").exists())

    def test_registration_and_login_pages_link_to_each_other(self):
        register = reverse("accounts:register")
        login = reverse("accounts:login")

        self.assertContains(self.client.get(register), login)
        self.assertContains(self.client.get(login), register)
        self.assertNotContains(self.client.get(reverse("common:home")), register)

    @modify_settings(
        MIDDLEWARE={"append": "django.contrib.auth.middleware.LoginRequiredMiddleware"}
    )
    def test_registration_remains_public_with_login_required_middleware(self):
        response = self.client.get(reverse("accounts:register"))

        self.assertEqual(response.status_code, 200)


class ProfileViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("member@example.com", PASSWORD)
        cls.other = User.objects.create_user("other@example.com", PASSWORD)

    def test_anonymous_users_are_redirected_to_login(self):
        for name in ("accounts:profile", "accounts:profile_edit"):
            with self.subTest(page=name):
                path = reverse(name)
                self.assertRedirects(
                    self.client.get(path),
                    f'{reverse("accounts:login")}?next={path}',
                    fetch_redirect_response=False,
                )

    def test_member_edits_only_own_profile_and_updates_menu(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {"display_name": "Alex Smith", "user": self.other.pk},
            follow=True,
        )

        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertEqual(Profile.objects.get(user=self.user).display_name, "Alex Smith")
        self.assertEqual(Profile.objects.get(user=self.other).display_name, "")
        self.assertContains(response, "Alex Smith")
        self.assertContains(response, ">AS</span>")
        self.assertContains(response, f'href="{reverse("accounts:profile_edit")}"')

    def test_member_sets_the_monthly_summary_preference(self):
        self.client.force_login(self.user)
        self.assertTrue(Profile.objects.get(user=self.user).monthly_summary)
        self.assertContains(
            self.client.get(reverse("accounts:profile_edit")), "Email me a monthly summary"
        )

        for data, expected, shown in (
            ({}, False, "Off"),
            ({"monthly_summary": "on"}, True, "Emailed on the 1st"),
        ):
            with self.subTest(data=data):
                response = self.client.post(
                    reverse("accounts:profile_edit"), {"display_name": "", **data}, follow=True
                )
                self.assertEqual(Profile.objects.get(user=self.user).monthly_summary, expected)
                self.assertContains(response, shown)

    def test_invalid_display_name_does_not_change_profile(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("accounts:profile_edit"), {"display_name": "x" * 101}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("display_name", response.context["form"].errors)
        self.assertEqual(Profile.objects.get(user=self.user).display_name, "")

    def test_edit_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(
            reverse("accounts:profile_edit"), {"display_name": "Changed"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Profile.objects.get(user=self.user).display_name, "")

    def test_read_only_member_can_view_but_not_edit(self):
        self.user.groups.set([Group.objects.get(name=Role.READ_ONLY_MEMBERS)])
        self.client.force_login(self.user)

        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, self.user.email)
        self.assertNotContains(response, f'href="{reverse("accounts:profile_edit")}"')
        self.assertEqual(
            self.client.get(reverse("accounts:profile_edit")).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                reverse("accounts:profile_edit"), {"display_name": "Changed"}
            ).status_code,
            403,
        )
        self.assertEqual(Profile.objects.get(user=self.user).display_name, "")

    def test_user_without_profile_permissions_has_no_links_or_access(self):
        self.user.groups.clear()
        self.client.force_login(self.user)

        response = self.client.get(reverse("common:home"))
        for name in ("accounts:profile", "accounts:profile_edit"):
            with self.subTest(page=name):
                path = reverse(name)
                self.assertNotContains(response, f'href="{path}"')
                self.assertEqual(self.client.get(path).status_code, 403)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordResetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("member@example.com", PASSWORD)

    def test_reset_email_sets_password_and_cannot_be_reused(self):
        response = self.client.post(
            reverse("accounts:password_reset"), {"email": self.user.email}
        )

        self.assertRedirects(
            response,
            reverse("accounts:password_reset_done"),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.user.email])
        self.assertEqual(message.subject, "Reset your Budgie password")
        reset_url = next(
            line for line in message.body.splitlines() if line.startswith("http")
        )
        reset_path = urlsplit(reset_url).path

        response = self.client.get(reset_path, follow=True)
        self.assertTrue(response.context["validlink"])
        set_password_path = response.request["PATH_INFO"]
        new_password = "a different and unusual passphrase"
        response = self.client.post(
            set_password_path,
            {"new_password1": new_password, "new_password2": new_password},
            follow=True,
        )

        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.assertContains(response, "Your password has been set.")
        self.assertTrue(
            self.client.login(username=self.user.email, password=new_password)
        )
        self.client.logout()
        response = self.client.get(reset_path)
        self.assertFalse(response.context["validlink"])

    def test_unknown_email_shows_same_completion_page_without_sending_email(self):
        known_response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": self.user.email},
            follow=True,
        )
        self.assertEqual(len(mail.outbox), 1)
        known_content = known_response.content

        mail.outbox.clear()
        unknown_response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "unknown@example.com"},
            follow=True,
        )

        self.assertEqual(unknown_response.status_code, 200)
        self.assertEqual(unknown_response.content, known_content)
        self.assertEqual(mail.outbox, [])


class PasswordChangeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("member@example.com", PASSWORD)

    def test_password_change_requires_login(self):
        url = reverse("accounts:password_change")
        for response in (self.client.get(url), self.client.post(url)):
            self.assertRedirects(
                response,
                f'{reverse("accounts:login")}?next={url}',
                fetch_redirect_response=False,
            )
        self.assertNotContains(self.client.get(reverse("common:home")), url)

    def test_menu_and_password_change_available_without_profile_permissions(self):
        self.user.groups.clear()
        self.client.force_login(self.user)
        url = reverse("accounts:password_change")

        self.assertContains(self.client.get(reverse("common:home")), url)
        response = self.client.get(url)
        self.assertContains(response, 'name="old_password"')
        self.assertContains(response, 'name="new_password1"')
        self.assertContains(response, 'name="new_password2"')
        for field in response.context["form"].fields.values():
            self.assertIn("form-control", field.widget.attrs["class"])

    def test_change_keeps_current_session_and_invalidates_other_sessions(self):
        self.user.groups.clear()
        self.client.force_login(self.user)
        other_client = Client()
        other_client.force_login(self.user)
        new_password = "a different and unusual passphrase"
        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": PASSWORD,
                "new_password1": new_password,
                "new_password2": new_password,
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("common:home"))
        self.assertContains(response, "Your password was changed.")
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertContains(response, reverse("accounts:logout"))
        self.assertRedirects(
            other_client.get(reverse("accounts:profile")),
            f'{reverse("accounts:login")}?next={reverse("accounts:profile")}',
            fetch_redirect_response=False,
        )
        self.assertFalse(Client().login(username=self.user.email, password=PASSWORD))
        self.assertTrue(Client().login(username=self.user.email, password=new_password))

    def test_invalid_password_changes_are_rejected(self):
        self.client.force_login(self.user)
        valid_new_password = "a different and unusual passphrase"
        cases = [
            ("incorrect", valid_new_password, valid_new_password, "old_password"),
            (PASSWORD, "short", "short", "new_password2"),
            (PASSWORD, valid_new_password, "another different passphrase", "new_password2"),
        ]
        for old_password, new_password1, new_password2, field in cases:
            with self.subTest(field=field, new_password=new_password1):
                response = self.client.post(
                    reverse("accounts:password_change"),
                    {
                        "old_password": old_password,
                        "new_password1": new_password1,
                        "new_password2": new_password2,
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
                self.user.refresh_from_db()
                self.assertTrue(self.user.check_password(PASSWORD))

    def test_password_change_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(
            reverse("accounts:password_change"),
            {
                "old_password": PASSWORD,
                "new_password1": "a different and unusual passphrase",
                "new_password2": "a different and unusual passphrase",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))


class AccountDeleteTests(TransactionTestCase):
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user("member@example.com", PASSWORD)
        self.profile = Profile.objects.get(user=self.user)
        self.profile.avatar.save("avatar.png", ContentFile(b"avatar"))
        self.avatar_name = self.profile.avatar.name
        self.storage = self.profile.avatar.storage
        self.client.force_login(self.user)
        self.url = reverse("accounts:delete")

    def test_deletes_own_account_and_related_data_only(self):
        other = User.objects.create_user("other@example.com", PASSWORD)
        own_type = Type.objects.filter(owner=self.user).earliest("pk")
        own_tag = Tag.objects.filter(owner=self.user).earliest("pk")
        other_type = Type.objects.filter(owner=other).earliest("pk")
        other_tag = Tag.objects.filter(owner=other).earliest("pk")
        own_transaction = Transaction.objects.create(
            owner=self.user, type=own_type, amount="12.00"
        )
        own_transaction.tags.add(own_tag)
        other_transaction = Transaction.objects.create(
            owner=other, type=other_type, amount="23.00"
        )
        other_transaction.tags.add(other_tag)
        user_id = self.user.pk
        other_id = other.pk

        self.assertContains(self.client.get(reverse("common:home")), self.url)
        self.assertContains(self.client.get(self.url), "permanently deleted")
        response = self.client.post(
            self.url,
            {"password": PASSWORD, "user": other_id},
            follow=True,
        )

        self.assertRedirects(response, reverse("common:home"))
        self.assertContains(response, "Your account was deleted.")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(User.objects.filter(pk=user_id).exists())
        self.assertFalse(Profile.objects.filter(user_id=user_id).exists())
        self.assertFalse(Type.objects.filter(owner_id=user_id).exists())
        self.assertFalse(Tag.objects.filter(owner_id=user_id).exists())
        self.assertFalse(Transaction.objects.filter(owner_id=user_id).exists())
        self.assertFalse(self.storage.exists(self.avatar_name))
        self.assertTrue(User.objects.filter(pk=other_id).exists())
        self.assertTrue(Profile.objects.filter(user_id=other_id).exists())
        self.assertTrue(Type.objects.filter(pk=other_type.pk).exists())
        self.assertTrue(Tag.objects.filter(pk=other_tag.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=other_transaction.pk).exists())
        self.assertTrue(other_transaction.tags.filter(pk=other_tag.pk).exists())

    def test_incorrect_password_keeps_account_and_session(self):
        own_type = Type.objects.filter(owner=self.user).earliest("pk")
        own_tag = Tag.objects.filter(owner=self.user).earliest("pk")
        own_transaction = Transaction.objects.create(
            owner=self.user, type=own_type, amount="12.00"
        )
        response = self.client.post(self.url, {"password": "incorrect"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("password", response.context["form"].errors)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertTrue(Profile.objects.filter(user=self.user).exists())
        self.assertTrue(Type.objects.filter(pk=own_type.pk).exists())
        self.assertTrue(Tag.objects.filter(pk=own_tag.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=own_transaction.pk).exists())
        self.assertTrue(self.storage.exists(self.avatar_name))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_password_whitespace_is_preserved(self):
        password = f" {PASSWORD} "
        self.user.set_password(password)
        self.user.save(update_fields=["password"])
        self.client.force_login(self.user)
        user_id = self.user.pk

        response = self.client.post(self.url, {"password": password})

        self.assertRedirects(response, reverse("common:home"))
        self.assertFalse(User.objects.filter(pk=user_id).exists())

    def test_read_only_and_staff_cannot_delete_account(self):
        cases = [
            (Role.READ_ONLY_MEMBERS, False, False),
            (Role.MEMBERS, True, False),
            (Role.MEMBERS, True, True),
        ]
        for role, staff, superuser in cases:
            with self.subTest(role=role, staff=staff, superuser=superuser):
                self.user.groups.set([Group.objects.get(name=role)])
                self.user.is_staff = staff
                self.user.is_superuser = superuser
                self.user.save(update_fields=["is_staff", "is_superuser"])
                self.client.force_login(self.user)

                self.assertNotContains(self.client.get(reverse("common:home")), self.url)
                self.assertEqual(self.client.get(self.url).status_code, 403)
                self.assertEqual(
                    self.client.post(self.url, {"password": PASSWORD}).status_code,
                    403,
                )
                self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_anonymous_users_are_redirected_to_login(self):
        self.client.logout()
        for response in (self.client.get(self.url), self.client.post(self.url)):
            self.assertRedirects(
                response,
                f'{reverse("accounts:login")}?next={self.url}',
                fetch_redirect_response=False,
            )

    def test_delete_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(self.url, {"password": PASSWORD})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())


class AvatarViewTests(TransactionTestCase):
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user("avatar@example.com", PASSWORD)
        self.client.force_login(self.user)

    def test_upload_and_clear_avatar(self):
        url = reverse("accounts:profile_edit")
        response = self.client.get(url)
        self.assertContains(response, 'enctype="multipart/form-data"')

        image = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image, format="PNG")
        upload = SimpleUploadedFile("avatar.png", image.getvalue())
        response = self.client.post(url, {"display_name": "", "avatar": upload})

        self.assertRedirects(response, reverse("accounts:profile"))
        profile = Profile.objects.get(user=self.user)
        self.assertTrue(profile.avatar.storage.exists(profile.avatar.name))
        self.assertContains(self.client.get(reverse("common:home")), profile.avatar.url)
        self.assertContains(self.client.get(url), 'name="avatar-clear"')

        avatar_name = profile.avatar.name
        storage = profile.avatar.storage
        response = self.client.post(url, {"display_name": "", "avatar-clear": "on"})

        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertFalse(storage.exists(avatar_name))
        profile.refresh_from_db()
        self.assertFalse(profile.avatar)
