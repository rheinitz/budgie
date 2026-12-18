from functools import partial
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.base_user import AbstractBaseUser
from django.db import transaction

from apps.reports.constants import EXPORT_MAX_ACTIVE
from apps.reports.models import ACTIVE_STATUSES, Export
from apps.reports.tasks import export_transactions


class ExportLimitReached(Exception):
    pass


@transaction.atomic
def request_export(owner: AbstractBaseUser, filters: dict[str, str | int]) -> Export:
    """Create a pending export and queue its task once the row is committed."""
    # Locking the user row serializes one user's requests, so two at once
    # cannot both pass the limit check.
    get_user_model().objects.select_for_update().get(pk=owner.pk)
    active = Export.objects.filter(owner=owner, status__in=ACTIVE_STATUSES).count()
    if active >= EXPORT_MAX_ACTIVE:
        raise ExportLimitReached(
            f"You already have {EXPORT_MAX_ACTIVE} exports in progress. "
            "Wait for one to finish."
        )

    # The task ID is known up front, so the row can store it before the task exists.
    export = Export.objects.create(owner=owner, filters=filters, task_id=str(uuid4()))
    # Celery ships no type hints, so Pyright misreads its bound task proxies.
    enqueue = partial(
        export_transactions.apply_async,  # pyright: ignore[reportArgumentType]
        args=[str(export.pk)],
        task_id=export.task_id,
    )
    transaction.on_commit(enqueue)
    return export
