from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class TagViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice@example.com")
        cls.bob = User.objects.create_user("bob@example.com")
        cls.alice_tag = Tag.objects.create(owner=cls.alice, name="alice-tag")
        cls.bob_tag = Tag.objects.create(owner=cls.bob, name="bob-tag")
        cls.alice_transaction = Transaction.objects.create(
            owner=cls.alice,
            type=Type.objects.create(owner=cls.alice, category="expense", name="Food"),
            amount="10.00",
            description="Alice transaction",
            date=date.today(),
        )
        cls.bob_transaction = Transaction.objects.create(
            owner=cls.bob,
            type=Type.objects.create(owner=cls.bob, category="expense", name="Food"),
            amount="20.00",
            description="Bob transaction",
            date=date.today(),
        )
        cls.bob_transaction.tags.add(cls.bob_tag)

    def setUp(self):
        self.client.force_login(self.bob)

    def test_list_shows_only_own_tags(self):
        response = self.client.get(reverse("tags:list"))

        self.assertContains(response, "bob-tag")
        self.assertNotContains(response, "alice-tag")

    def test_pages_for_another_users_tag_return_404(self):
        for action in ("detail", "edit", "delete"):
            with self.subTest(action=action):
                url = reverse(f"tags:{action}", args=[self.alice_tag.pk])

                self.assertEqual(self.client.get(url).status_code, 404)
                if action != "detail":
                    self.assertEqual(self.client.post(url).status_code, 404)

        self.assertTrue(Tag.objects.filter(pk=self.alice_tag.pk).exists())

    def test_create_assigns_owner_and_allows_another_users_name(self):
        response = self.client.post(
            reverse("tags:add"), {"name": "Alice Tag", "color": "primary"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Tag.objects.filter(owner=self.bob, name="alice-tag").exists())

    def test_create_rejects_own_duplicate_ignoring_case(self):
        response = self.client.post(
            reverse("tags:add"), {"name": "Bob Tag", "color": "primary"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)

    def test_owner_can_edit_and_delete_own_tag(self):
        response = self.client.post(
            reverse("tags:edit", args=[self.bob_tag.pk]),
            {"name": "renamed", "color": "primary"},
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(reverse("tags:delete", args=[self.bob_tag.pk]))

        self.assertRedirects(response, reverse("tags:list"))
        self.assertFalse(Tag.objects.filter(pk=self.bob_tag.pk).exists())
        self.assertTrue(Transaction.objects.filter(pk=self.bob_transaction.pk).exists())

    def test_tag_pages_show_only_own_transactions(self):
        # Forms prevent this link; the pages must still not leak other budgets.
        self.alice_transaction.tags.add(self.bob_tag)

        detail = self.client.get(reverse("tags:detail", args=[self.bob_tag.pk]))
        delete = self.client.get(reverse("tags:delete", args=[self.bob_tag.pk]))

        self.assertContains(detail, "Bob transaction")
        self.assertNotContains(detail, "Alice transaction")
        self.assertEqual(delete.context["transaction_count"], 1)
