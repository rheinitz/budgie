from django.http import HttpResponse
# Pylance's bundled Django stubs omit this helper.
from django.utils.http import content_disposition_header  # pyright: ignore[reportAttributeAccessIssue]

from apps.reports.models import Export

# nginx serves this prefix from the private volume, only for internal redirects.
PROTECTED_EXPORTS_URL = "/protected/exports/"


def accel_response(export: Export) -> HttpResponse:
    """Let nginx send the export's file after Django has checked access."""
    response = HttpResponse(content_type="text/csv")
    response["X-Accel-Redirect"] = f"{PROTECTED_EXPORTS_URL}{export.file.name}"
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=export.download_filename
    )
    return response
