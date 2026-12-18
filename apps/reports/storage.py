from django.core.files.storage import FileSystemStorage, Storage
# Pylance's bundled Django stubs omit the storages handler.
from django.core.files.storage import storages  # pyright: ignore[reportAttributeAccessIssue]


class PrivateFileSystemStorage(FileSystemStorage):
    """Files outside MEDIA_ROOT that have no public URL.

    FileSystemStorage falls back to MEDIA_URL when base_url is None, so url()
    is disabled instead. Downloads go through a view that checks the owner.
    """

    def url(self, name: str | None) -> str:
        raise ValueError("Private files have no URL; serve them through a view.")


def get_export_storage() -> Storage:
    # A callable keeps the storage settings out of migrations.
    return storages["exports"]


def export_upload_to(instance, filename: str) -> str:
    return f"{instance.pk}.csv"
