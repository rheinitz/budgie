from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class BudgetAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin@example.com", "admin pass")
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_type = Type.objects.create(
            owner=cls.alice, category="expense", name="Food"
        )
        cls.bob_type = Type.objects.create(owner=cls.bob, category="income", name="Pay")
        cls.alice_tag = Tag.objects.create(owner=cls.alice, name="trip")
        cls.bob_tag = Tag.objects.create(owner=cls.bob, name="work")
        cls.transaction = Transaction.objects.create(
            owner=cls.bob, type=cls.bob_type, amount="10.00", date=date.today()
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_transaction_rejects_another_owners_type_or_tag(self):
        for transaction_type, tags, field in (
            (self.alice_type, [], "type"),
            (self.bob_type, [self.alice_tag.pk], "tags"),
        ):
            with self.subTest(field=field):
                response = self.client.post(
                    reverse("admin:transactions_transaction_add"),
                    {
                        "owner": self.bob.pk,
                        "type": transaction_type.pk,
                        "tags": tags,
                        "date": date.today().isoformat(),
                        "amount": "20.00",
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["adminform"].form.errors)

        self.assertEqual(Transaction.objects.count(), 1)

    def test_owner_is_set_on_add_and_read_only_afterwards(self):
        for model, obj in (
            ("categories_type", self.bob_type),
            ("tags_tag", self.bob_tag),
            ("transactions_transaction", self.transaction),
        ):
            with self.subTest(model=model):
                add = self.client.get(reverse(f"admin:{model}_add"))
                change = self.client.get(
                    reverse(f"admin:{model}_change", args=[obj.pk])
                )

                self.assertNotIn("owner", add.context["adminform"].readonly_fields)
                self.assertIn("owner", change.context["adminform"].readonly_fields)
