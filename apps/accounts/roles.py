from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ImproperlyConfigured
from django.db import models, transaction

from apps.accounts.models import User


class Role(models.TextChoices):
    MEMBERS = "Members"
    READ_ONLY_MEMBERS = "Read-only members"
    SUPPORT = "Support"
    AUDITORS = "Auditors"


VIEW_BUDGET = [
    "categories.view_type",
    "tags.view_tag",
    "transactions.view_transaction",
]

EDIT_BUDGET = [
    "categories.add_type",
    "categories.change_type",
    "categories.delete_type",
    "tags.add_tag",
    "tags.change_tag",
    "tags.delete_tag",
    "transactions.add_transaction",
    "transactions.change_transaction",
    "transactions.delete_transaction",
]

# An export is a read of your own budget, so viewers may request one.
EXPORT_BUDGET = [
    "reports.view_export",
    "reports.add_export",
]

ROLE_PERMISSIONS = {
    Role.MEMBERS: [
        *VIEW_BUDGET,
        *EDIT_BUDGET,
        *EXPORT_BUDGET,
        "accounts.delete_own_account",
        "accounts.view_profile",
        "accounts.change_profile",
    ],
    Role.READ_ONLY_MEMBERS: [
        *VIEW_BUDGET,
        *EXPORT_BUDGET,
        "accounts.view_profile",
    ],
    Role.SUPPORT: [
        "accounts.view_user",
        "accounts.change_user",
        "accounts.view_profile",
    ],
    Role.AUDITORS: [
        *VIEW_BUDGET,
        "reports.view_export",
        "accounts.view_user",
        "accounts.view_profile",
        "auth.view_group",
        "admin.view_logentry",
    ],
}


@transaction.atomic
def sync_role_groups() -> None:
    """Make each role group's permissions match ROLE_PERMISSIONS."""
    for role, permission_names in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=role)
        group.permissions.set([get_permission(name) for name in permission_names])


def get_permission(name: str) -> Permission:
    app_label, codename = name.split(".")
    try:
        return Permission.objects.get(
            content_type__app_label=app_label, codename=codename
        )
    except Permission.DoesNotExist:
        raise ImproperlyConfigured(f"Unknown permission: {name}") from None


def assign_default_role(user: User) -> None:
    user.groups.add(Group.objects.get(name=Role.MEMBERS))
