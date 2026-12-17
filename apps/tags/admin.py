from django.contrib import admin

from apps.common.admin import OwnedAdmin
from apps.tags.models import Tag


@admin.register(Tag)
class TagAdmin(OwnedAdmin):
    list_display = ["name", "color", "owner"]
    list_filter = ["owner"]
    list_select_related = ["owner"]
    ordering = ["name"]
