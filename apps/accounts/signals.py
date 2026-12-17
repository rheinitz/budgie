from functools import partial

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.accounts.models import Profile
from apps.accounts.roles import assign_default_role, sync_role_groups


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw, using, **kwargs):
    if created and not raw:
        Profile.objects.using(using).create(user_id=instance.pk)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def assign_member_role(sender, instance, created, raw, using, **kwargs):
    if created and not raw and not instance.is_staff and not instance.is_superuser:
        assign_default_role(instance)


@receiver(pre_save, sender=Profile)
def remember_previous_avatar(sender, instance, raw, using, update_fields, **kwargs):
    instance._previous_avatar_name = None
    if raw or not instance.pk or (update_fields is not None and "avatar" not in update_fields):
        return

    previous_name = (
        Profile.objects.using(using)
        .filter(pk=instance.pk)
        .values_list("avatar", flat=True)
        .first()
    )
    if previous_name and (
        previous_name != instance.avatar.name or not instance.avatar._committed
    ):
        instance._previous_avatar_name = previous_name


@receiver(post_save, sender=Profile)
def delete_replaced_avatar(sender, instance, raw, using, **kwargs):
    previous_name = getattr(instance, "_previous_avatar_name", None)
    if not raw and previous_name:
        storage = instance._meta.get_field("avatar").storage
        transaction.on_commit(partial(storage.delete, previous_name), using=using)
    instance._previous_avatar_name = None


@receiver(post_delete, sender=Profile)
def delete_profile_avatar(sender, instance, using, **kwargs):
    if instance.avatar.name:
        storage = instance.avatar.storage
        transaction.on_commit(partial(storage.delete, instance.avatar.name), using=using)


def sync_roles_after_migrate(sender, **kwargs):
    # Accounts is last in INSTALLED_APPS so the other apps' permissions exist.
    sync_role_groups()
