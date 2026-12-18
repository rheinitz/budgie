from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.categories.models import Type
from apps.transactions.models import Transaction


class TypeViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_type = Type.objects.create(
            owner=cls.alice, category="expense", name="Alice type"
        )
        cls.bob_type = Type.objects.create(
            owner=cls.bob, category="income", name="Bob type"
        )
        Transaction.objects.create(
            owner=cls.bob, type=cls.bob_type, amount="5.00", date=date.today()
        )

    def setUp(self):
        self.client.force_login(self.bob)

    def test_list_shows_only_own_types(self):
        response = self.client.get(reverse("types:list"))

        self.assertContains(response, "Bob type")
        self.assertNotContains(response, "Alice type")

    def test_detail_markup_balances_containers_with_and_without_transactions(self):
        empty_type = Type.objects.get(owner=self.bob, name="Groceries")
        for budget_type in (self.bob_type, empty_type):
            with self.subTest(budget_type=budget_type.name):
                response = self.client.get(
                    reverse("types:detail", args=[budget_type.pk])
                )
                html = response.content.decode()

                self.assertEqual(html.count("<div"), html.count("</div>"))

    def test_pages_for_another_users_type_return_404(self):
        for action in ("detail", "edit", "delete"):
            with self.subTest(action=action):
                url = reverse(f"types:{action}", args=[self.alice_type.pk])

                self.assertEqual(self.client.get(url).status_code, 404)
                if action != "detail":
                    self.assertEqual(self.client.post(url).status_code, 404)

        self.assertTrue(Type.objects.filter(pk=self.alice_type.pk).exists())

    def test_create_assigns_owner_and_allows_another_users_name(self):
        response = self.client.post(
            reverse("types:add"), {"category": "expense", "name": "Alice type"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Type.objects.filter(owner=self.bob, name="Alice type").exists())

    def test_create_rejects_own_duplicate_ignoring_case(self):
        response = self.client.post(
            reverse("types:add"), {"category": "income", "name": "BOB TYPE"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)

    def test_owner_can_edit_own_type(self):
        response = self.client.post(
            reverse("types:edit", args=[self.bob_type.pk]),
            {"category": "income", "name": "Renamed"},
        )

        self.assertEqual(response.status_code, 302)
        self.bob_type.refresh_from_db()
        self.assertEqual(self.bob_type.name, "Renamed")

    def test_owner_can_delete_unused_type(self):
        unused = Type.objects.create(owner=self.bob, category="expense", name="Unused")

        response = self.client.post(reverse("types:delete", args=[unused.pk]))

        self.assertRedirects(response, reverse("types:list"))
        self.assertFalse(Type.objects.filter(pk=unused.pk).exists())

    def test_type_with_transactions_is_not_deleted(self):
        response = self.client.post(reverse("types:delete", args=[self.bob_type.pk]))

        self.assertContains(
            response, "This type was not deleted because it has transactions."
        )
        self.assertTrue(Type.objects.filter(pk=self.bob_type.pk).exists())
