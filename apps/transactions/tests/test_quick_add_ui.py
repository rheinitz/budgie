from datetime import date

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import Role


class QuickAddUITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("quick-add-member@example.com")
        cls.read_only_member = User.objects.create_user("quick-add-reader@example.com")
        cls.read_only_member.groups.set([Group.objects.get(name=Role.READ_ONLY_MEMBERS)])
        today = date.today()
        cls.month_url = reverse("transactions:month", args=[today.year, today.month])

    def test_quick_add_button_dialog_and_script_are_only_shown_to_editors(self):
        self.client.force_login(self.member)
        member_response = self.client.get(self.month_url)

        self.assertContains(member_response, "Quick add")
        self.assertContains(member_response, 'id="quick-add-modal"')
        self.assertContains(member_response, 'id="quick-add-form"')
        self.assertContains(member_response, 'data-currency-symbol="€"')
        self.assertContains(member_response, "static/js/quick_add.js")

        self.client.force_login(self.read_only_member)
        read_only_response = self.client.get(self.month_url)

        self.assertNotContains(read_only_response, "Quick add")
        self.assertNotContains(read_only_response, 'id="quick-add-modal"')
        self.assertNotContains(read_only_response, "static/js/quick_add.js")

    def test_quick_add_data_urls_use_the_named_api_routes(self):
        urls = {
            "transaction-url": reverse("api:transaction-list"),
            "type-url": reverse("api:type-list"),
            "tag-url": reverse("api:tag-list"),
            "summary-url": reverse(
                "api:summary",
                kwargs={"year": date.today().year, "month": date.today().month},
            ),
        }

        self.client.force_login(self.member)
        response = self.client.get(self.month_url)
        for data_name, url in urls.items():
            with self.subTest(data_name=data_name):
                self.assertContains(response, f'data-{data_name}="{url}"')
