from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class TransactionModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_type = Type.objects.create(
            owner=cls.alice, category="expense", name="Food"
        )

    def test_clean_rejects_another_users_type(self):
        transaction = Transaction(
            owner=self.bob, type=self.alice_type, amount="5.00", date=date.today()
        )

        with self.assertRaisesMessage(ValidationError, "belonging to the owner"):
            transaction.full_clean()

    def test_deleting_a_user_deletes_only_their_budget(self):
        bob_type = Type.objects.create(owner=self.bob, category="expense", name="Food")
        alice_transaction = Transaction.objects.create(
            owner=self.alice, type=self.alice_type, amount="5.00", date=date.today()
        )
        bob_transaction = Transaction.objects.create(
            owner=self.bob, type=bob_type, amount="5.00", date=date.today()
        )
        Tag.objects.create(owner=self.alice, name="trip")

        self.alice.delete()

        self.assertFalse(Transaction.objects.filter(pk=alice_transaction.pk).exists())
        self.assertFalse(Type.objects.filter(owner_id=self.alice.pk).exists())
        self.assertFalse(Tag.objects.filter(owner_id=self.alice.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=bob_transaction.pk).exists())
