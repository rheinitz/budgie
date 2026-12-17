from datetime import date

from django.test import TestCase

from apps.accounts.models import User
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.forms import TransactionFilterForm, TransactionForm


class OwnedChoicesTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_type = Type.objects.create(
            owner=cls.alice, category="expense", name="Food"
        )
        cls.bob_type = Type.objects.create(
            owner=cls.bob, category="expense", name="Food"
        )
        cls.alice_tag = Tag.objects.create(owner=cls.alice, name="trip")
        cls.bob_tag = Tag.objects.create(owner=cls.bob, name="trip")


class TransactionFormTests(OwnedChoicesTestData):
    def form_data(self, transaction_type: Type, tag: Tag) -> dict[str, object]:
        return {
            "date": date.today().isoformat(),
            "type": transaction_type.pk,
            "amount": "12.50",
            "tags": [tag.pk],
        }

    def test_choices_are_limited_to_owner(self):
        form = TransactionForm(owner=self.bob)

        self.assertQuerySetEqual(form.fields["type"].queryset, [self.bob_type])
        self.assertQuerySetEqual(form.fields["tags"].queryset, [self.bob_tag])

    def test_rejects_another_users_type_or_tag(self):
        for transaction_type, tag, field in (
            (self.alice_type, self.bob_tag, "type"),
            (self.bob_type, self.alice_tag, "tags"),
        ):
            with self.subTest(field=field):
                form = TransactionForm(
                    self.form_data(transaction_type, tag), owner=self.bob
                )

                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_saves_transaction_for_owner(self):
        form = TransactionForm(
            self.form_data(self.bob_type, self.bob_tag), owner=self.bob
        )

        transaction = form.save()

        self.assertEqual(transaction.owner, self.bob)
        self.assertEqual(list(transaction.tags.all()), [self.bob_tag])


class TransactionFilterFormTests(OwnedChoicesTestData):
    def test_tag_choices_are_limited_to_owner(self):
        form = TransactionFilterForm(owner=self.bob)

        self.assertQuerySetEqual(form.fields["tag"].queryset, [self.bob_tag])

    def test_rejects_another_users_tag(self):
        form = TransactionFilterForm({"tag": self.alice_tag.pk}, owner=self.bob)

        self.assertFalse(form.is_valid())
        self.assertIn("tag", form.errors)
