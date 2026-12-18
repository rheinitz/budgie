from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.categories.constants import STARTER_TYPES
from apps.categories.models import Type


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_starter_types(sender, instance, created, raw, using, **kwargs):
    if created and not raw:
        Type.objects.using(using).bulk_create(
            [
                Type(owner_id=instance.pk, category=category, name=name)
                for category, name in STARTER_TYPES
            ]
        )
