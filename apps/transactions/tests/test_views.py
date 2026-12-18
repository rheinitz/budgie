from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class TransactionViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_type = Type.objects.create(
            owner=cls.alice, category="expense", name="Food"
        )
        cls.bob_type = Type.objects.create(owner=cls.bob, category="income", name="Pay")
        cls.alice_tag = Tag.objects.create(owner=cls.alice, name="trip")
        cls.bob_tag = Tag.objects.create(owner=cls.bob, name="work")
        cls.alice_transaction = Transaction.objects.create(
            owner=cls.alice,
            type=cls.alice_type,
            amount="10.00",
            description="Alice transaction",
            date=date.today(),
        )
        cls.bob_transaction = Transaction.objects.create(
            owner=cls.bob,
            type=cls.bob_type,
            amount="90.00",
            description="Bob transaction",
            date=date.today(),
        )

    def setUp(self):
        self.client.force_login(self.bob)

    def form_data(self, transaction_type: Type, description: str) -> dict:
        return {
            "date": date.today().isoformat(),
            "type": transaction_type.pk,
            "amount": "7.00",
            "description": description,
            "tags": [self.bob_tag.pk],
        }

    def test_list_and_month_show_only_own_transactions_and_totals(self):
        today = date.today()
        for url in (
            reverse("transactions:list"),
            reverse("transactions:month", args=[today.year, today.month]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, "Bob transaction")
                self.assertNotContains(response, "Alice transaction")
                self.assertEqual(response.context["totals"].income, Decimal("90.00"))
                self.assertEqual(response.context["totals"].expenses, Decimal("0.00"))

    def test_invalid_filter_still_shows_only_own_transactions(self):
        response = self.client.get(
            reverse("transactions:list"), {"tag": self.alice_tag.pk}
        )

        self.assertIn("tag", response.context["filter_form"].errors)
        self.assertContains(response, "Bob transaction")
        self.assertNotContains(response, "Alice transaction")

    def test_pages_for_another_users_transaction_return_404(self):
        for action in ("detail", "edit", "delete"):
            with self.subTest(action=action):
                url = reverse(
                    f"transactions:{action}", args=[self.alice_transaction.pk]
                )

                self.assertEqual(self.client.get(url).status_code, 404)
                if action != "detail":
                    self.assertEqual(self.client.post(url).status_code, 404)

        self.assertTrue(
            Transaction.objects.filter(pk=self.alice_transaction.pk).exists()
        )

    def test_create_assigns_owner(self):
        response = self.client.post(
            reverse("transactions:add"), self.form_data(self.bob_type, "New")
        )

        self.assertEqual(response.status_code, 302)
        transaction = Transaction.objects.get(description="New")
        self.assertEqual(transaction.owner, self.bob)

    def test_create_rejects_forged_type_from_another_user(self):
        response = self.client.post(
            reverse("transactions:add"), self.form_data(self.alice_type, "Forged")
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("type", response.context["form"].errors)
        self.assertFalse(Transaction.objects.filter(description="Forged").exists())

    def test_owner_can_edit_and_delete_own_transaction(self):
        edit_url = reverse("transactions:edit", args=[self.bob_transaction.pk])
        response = self.client.post(edit_url, self.form_data(self.bob_type, "Edited"))
        self.assertEqual(response.status_code, 302)
        self.bob_transaction.refresh_from_db()
        self.assertEqual(self.bob_transaction.description, "Edited")

        delete_url = reverse("transactions:delete", args=[self.bob_transaction.pk])
        response = self.client.post(delete_url)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            Transaction.objects.filter(pk=self.bob_transaction.pk).exists()
        )

    def test_create_page_asks_for_a_type_when_user_has_none(self):
        user = User.objects.create_user("new@example.com")
        Type.objects.filter(owner=user).delete()
        self.client.force_login(user)

        response = self.client.get(reverse("transactions:add"))

        self.assertContains(response, "Create a type before adding a transaction.")
