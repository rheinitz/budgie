from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.tags.constants import STARTER_TAGS
from apps.tags.models import Tag


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_starter_tags(sender, instance, created, raw, using, **kwargs):
    if created and not raw:
        Tag.objects.using(using).bulk_create(
            [
                Tag(owner_id=instance.pk, name=name, color=color)
                for name, color in STARTER_TAGS
            ]
        )
