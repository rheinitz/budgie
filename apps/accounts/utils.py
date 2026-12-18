from pathlib import Path
from uuid import uuid4


def avatar_upload_to(instance, filename: str) -> str:
    return f"avatars/{uuid4()}{Path(filename).suffix.lower()}"
