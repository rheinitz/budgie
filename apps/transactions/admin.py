from typing import Any

from django import forms
from django.contrib import admin

from apps.common.admin import OwnedAdmin
from apps.transactions.models import Transaction


class TransactionAdminForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ["owner", "type", "tags", "amount", "description", "date"]

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean()
        owner = cleaned_data.get("owner")
        if owner is None and self.instance.owner_id:
            owner = self.instance.owner
        tags = cleaned_data.get("tags")
        if owner and tags is not None and tags.exclude(owner=owner).exists():
            self.add_error("tags", "Choose tags belonging to the owner.")
        return cleaned_data


@admin.register(Transaction)
class TransactionAdmin(OwnedAdmin):
    form = TransactionAdminForm
    list_display = ["date", "type", "amount", "owner"]
    list_filter = ["type__category", "tags", "owner"]
    ordering = ["-date", "-created_at"]
    list_select_related = ["type", "owner"]
