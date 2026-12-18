from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.categories.models import Type


class TypeModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        Type.objects.create(owner=cls.alice, category="expense", name="Rent")

    def test_name_is_unique_per_owner_and_category_ignoring_case(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Type.objects.create(owner=self.alice, category="expense", name="RENT")

    def test_name_can_be_reused_by_other_owners_and_categories(self):
        Type.objects.create(owner=self.bob, category="expense", name="Rent")
        Type.objects.create(owner=self.alice, category="income", name="Rent")

        self.assertEqual(Type.objects.filter(name="Rent").count(), 3)

    def test_clean_explains_duplicate_name(self):
        duplicate = Type(owner=self.alice, category="expense", name="rent")

        with self.assertRaisesMessage(ValidationError, "already exists in Expense"):
            duplicate.full_clean()
