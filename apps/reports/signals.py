from functools import partial

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.reports.models import Export


@receiver(post_delete, sender=Export)
def delete_export_file(sender, instance, using, **kwargs):
    # Delete only after commit, so a rolled-back delete keeps its file.
    if instance.file.name:
        storage = instance.file.storage
        transaction.on_commit(partial(storage.delete, instance.file.name), using=using)
