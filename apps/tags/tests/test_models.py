from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.tags.models import Tag


class TagModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        Tag.objects.create(owner=cls.alice, name="trip")

    def test_name_is_unique_per_owner_ignoring_case(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Tag.objects.create(owner=self.alice, name="TRIP")

    def test_name_can_be_reused_by_another_owner(self):
        Tag.objects.create(owner=self.bob, name="trip")

        self.assertEqual(Tag.objects.filter(name="trip").count(), 2)
