from django.contrib import admin

from apps.categories.models import Type
from apps.common.admin import OwnedAdmin


@admin.register(Type)
class TypeAdmin(OwnedAdmin):
    list_display = ["name", "category", "owner", "created_at"]
    list_filter = ["category", "owner"]
    list_select_related = ["owner"]
    ordering = ["category", "name"]
