from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group
from django.core.exceptions import ImproperlyConfigured
from django.db.models.signals import post_migrate
from django.test import TestCase

from apps.accounts.models import User
from apps.accounts.roles import ROLE_PERMISSIONS, Role, sync_role_groups

VIEW_BUDGET = {
    "categories.view_type",
    "tags.view_tag",
    "transactions.view_transaction",
}

EDIT_BUDGET = {
    "categories.add_type",
    "categories.change_type",
    "categories.delete_type",
    "tags.add_tag",
    "tags.change_tag",
    "tags.delete_tag",
    "transactions.add_transaction",
    "transactions.change_transaction",
    "transactions.delete_transaction",
}


EXPORT_BUDGET = {
    "reports.view_export",
    "reports.add_export",
}


def group_permissions(role: Role) -> set[str]:
    group = Group.objects.get(name=role)
    return {
        f"{app_label}.{codename}"
        for app_label, codename in group.permissions.values_list(
            "content_type__app_label", "codename"
        )
    }


class RoleGroupTests(TestCase):
    def test_groups_match_the_permission_matrix(self):
        expected = {
            Role.MEMBERS: VIEW_BUDGET | EDIT_BUDGET | EXPORT_BUDGET | {
                "accounts.delete_own_account",
                "accounts.view_profile",
                "accounts.change_profile",
            },
            Role.READ_ONLY_MEMBERS: VIEW_BUDGET | EXPORT_BUDGET | {
                "accounts.view_profile",
            },
            Role.SUPPORT: {
                "accounts.view_user",
                "accounts.change_user",
                "accounts.view_profile",
            },
            Role.AUDITORS: VIEW_BUDGET | {
                "reports.view_export",
                "accounts.view_user",
                "accounts.view_profile",
                "auth.view_group",
                "admin.view_logentry",
            },
        }

        for role, permissions in expected.items():
            with self.subTest(role=role):
                self.assertEqual(group_permissions(role), permissions)

    def test_sync_restores_edited_permissions_and_is_idempotent(self):
        expected = group_permissions(Role.READ_ONLY_MEMBERS)
        group = Group.objects.get(name=Role.READ_ONLY_MEMBERS)
        group.permissions.set(Group.objects.get(name=Role.MEMBERS).permissions.all())

        sync_role_groups()
        self.assertEqual(group_permissions(Role.READ_ONLY_MEMBERS), expected)

        sync_role_groups()
        self.assertEqual(group_permissions(Role.READ_ONLY_MEMBERS), expected)

    def test_migrate_restores_removed_permissions(self):
        expected = group_permissions(Role.MEMBERS)
        Group.objects.get(name=Role.MEMBERS).permissions.clear()
        config = apps.get_app_config("accounts")

        post_migrate.send(sender=config, app_config=config, using="default")

        self.assertEqual(group_permissions(Role.MEMBERS), expected)

    def test_unknown_permission_fails_without_changing_groups(self):
        expected = group_permissions(Role.MEMBERS)

        with patch.dict(ROLE_PERMISSIONS, {Role.MEMBERS: ["accounts.missing"]}):
            with self.assertRaisesMessage(ImproperlyConfigured, "accounts.missing"):
                sync_role_groups()

        self.assertEqual(group_permissions(Role.MEMBERS), expected)


class DefaultRoleTests(TestCase):
    def test_new_user_joins_members_only_when_created(self):
        user = User.objects.create_user("member@example.com")
        self.assertEqual(list(user.groups.values_list("name", flat=True)), [Role.MEMBERS])

        user.groups.clear()
        user.save()
        self.assertFalse(user.groups.exists())

    def test_staff_and_superusers_do_not_join_members(self):
        staff = User.objects.create_user("staff@example.com", is_staff=True)
        admin = User.objects.create_superuser("admin@example.com", "password")

        self.assertFalse(staff.groups.exists())
        self.assertFalse(admin.groups.exists())

    def test_raw_save_does_not_assign_a_role(self):
        user = User(email="fixture@example.com")
        user.set_unusable_password()
        user.save_base(raw=True)

        self.assertFalse(user.groups.exists())
