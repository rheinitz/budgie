from django.contrib import admin
from django.http import HttpRequest

from apps.common.admin import OwnedAdmin
from apps.reports.models import Export


@admin.register(Export)
class ExportAdmin(OwnedAdmin):
    list_display = ["id", "owner", "status", "row_count", "created_at", "expires_at"]
    list_filter = ["status"]
    list_select_related = ["owner"]
    search_fields = ["owner__email"]
    # Private files have no URL, so the admin shows the file name only.
    exclude = ["file"]
    readonly_fields = ["file_name"]

    @admin.display(description="File")
    def file_name(self, obj: Export) -> str:
        return obj.file.name or "-"

    # The worker creates and updates exports.
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Export | None = None) -> bool:
        return False
