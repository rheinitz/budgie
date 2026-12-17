from django.contrib import admin
from django.db import models
from django.http import HttpRequest


class OwnedAdmin(admin.ModelAdmin):
    def get_readonly_fields(
        self, request: HttpRequest, obj: models.Model | None = None
    ) -> tuple[str, ...]:
        fields = tuple(super().get_readonly_fields(request, obj))
        return (*fields, "owner") if obj else fields
