from django.test import TestCase

from apps.accounts.models import User
from apps.tags.models import Tag


class StarterTagTests(TestCase):
    def test_new_users_get_separate_starter_tags_only_once(self):
        alice = User.objects.create_user("alice@example.com")
        bob = User.objects.create_user("bob@example.com")
        expected = {("needs", "primary"), ("wants", "secondary")}

        for user in (alice, bob):
            self.assertEqual(
                set(Tag.objects.filter(owner=user).values_list("name", "color")),
                expected,
            )
            self.assertEqual(Tag.objects.filter(owner=user).count(), 2)

        Tag.objects.filter(owner=alice, name="needs").delete()
        alice.save()

        self.assertEqual(Tag.objects.filter(owner=alice).count(), 1)
        self.assertFalse(Tag.objects.filter(owner=alice, name="needs").exists())
        self.assertEqual(Tag.objects.filter(owner=bob).count(), 2)

    def test_raw_user_save_does_not_create_starter_tags(self):
        user = User(email="fixture@example.com")
        user.set_unusable_password()
        user.save_base(raw=True)

        self.assertFalse(Tag.objects.filter(owner=user).exists())
