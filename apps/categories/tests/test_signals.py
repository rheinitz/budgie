from django.test import TestCase

from apps.accounts.models import User
from apps.categories.models import Type


class StarterTypeTests(TestCase):
    def test_new_users_get_separate_starter_types_only_once(self):
        alice = User.objects.create_user("alice@example.com")
        bob = User.objects.create_user("bob@example.com")
        expected = {
            ("income", "Salary"),
            ("expense", "Groceries"),
            ("savings", "Emergency Fund"),
            ("investments", "Stocks"),
        }

        for user in (alice, bob):
            self.assertEqual(
                set(Type.objects.filter(owner=user).values_list("category", "name")),
                expected,
            )
            self.assertEqual(Type.objects.filter(owner=user).count(), 4)

        Type.objects.filter(owner=alice, name="Salary").delete()
        alice.save()

        self.assertEqual(Type.objects.filter(owner=alice).count(), 3)
        self.assertFalse(Type.objects.filter(owner=alice, name="Salary").exists())
        self.assertEqual(Type.objects.filter(owner=bob).count(), 4)

    def test_raw_user_save_does_not_create_starter_types(self):
        user = User(email="fixture@example.com")
        user.set_unusable_password()
        user.save_base(raw=True)

        self.assertFalse(Type.objects.filter(owner=user).exists())
