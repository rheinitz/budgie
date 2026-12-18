from pathlib import Path

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


MAX_AVATAR_SIZE = 2 * 1024 * 1024
AVATAR_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


def validate_avatar(file):
    if file.size > MAX_AVATAR_SIZE:
        raise ValidationError("The image must be no larger than 2 MB.")

    expected_format = AVATAR_FORMATS.get(Path(file.name).suffix.lower())
    if expected_format is None:
        raise ValidationError("Choose a JPEG, PNG or WebP image.")

    file.seek(0)
    try:
        with Image.open(file) as image:
            actual_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValidationError("Upload a valid image.") from exc
    finally:
        file.seek(0)

    if actual_format != expected_format:
        raise ValidationError("The image format must match its file extension.")
