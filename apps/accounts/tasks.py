from datetime import timedelta

from celery import shared_task
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.accounts.models import Profile

AVATAR_DIRECTORY = "avatars"

# A picture saved by an upload whose transaction has not committed yet is not
# referenced yet either, so only files older than this are removed.
ORPHAN_GRACE_PERIOD = timedelta(days=1)


@shared_task
def delete_orphaned_avatars() -> int:
    """Delete avatar files that no profile references, and return how many."""
    # Profile.avatar uses the default storage.
    storage = default_storage
    try:
        _, files = storage.listdir(AVATAR_DIRECTORY)
    except FileNotFoundError:
        return 0

    referenced = set(Profile.objects.exclude(avatar="").values_list("avatar", flat=True))
    cutoff = timezone.now() - ORPHAN_GRACE_PERIOD
    deleted = 0
    for filename in files:
        name = f"{AVATAR_DIRECTORY}/{filename}"
        if name in referenced or storage.get_modified_time(name) > cutoff:
            continue
        storage.delete(name)
        deleted += 1
    return deleted
