from collections.abc import Mapping
from datetime import date
from typing import Any

from django import forms
from django.contrib.auth.base_user import AbstractBaseUser
from django.core.exceptions import ValidationError
from django.db.models import Model

from apps.categories.choices import Category
from apps.common.constants import CURRENCY_SYMBOL
from apps.common.forms import BootstrapFormMixin, DisabledFieldsMixin, OwnedFormMixin
from apps.transactions.choices import TransactionPageSize, TransactionSort
from apps.transactions.models import Transaction
from apps.tags.models import Tag


# The filters a transaction list or export applies, by name.
FILTER_NAMES = ("q", "category", "tag", "start", "end", "sort")


def filter_values(cleaned: Mapping[str, Any]) -> dict[str, str | int]:
    """Return the set filters as JSON-friendly primitives, for hidden inputs and exports."""
    values: dict[str, str | int] = {}
    for name in FILTER_NAMES:
        value = cleaned.get(name)
        if value is None or value == "":
            continue
        if isinstance(value, Model):
            values[name] = value.pk
        elif isinstance(value, date):
            values[name] = value.isoformat()
        else:
            values[name] = value
    return values


def limit_choices_to_owner(field: forms.Field, owner: AbstractBaseUser) -> None:
    if not isinstance(field, forms.ModelChoiceField) or field.queryset is None:
        raise TypeError("Expected a model choice field with a queryset.")
    field.queryset = field.queryset.filter(owner=owner)


class TransactionForm(OwnedFormMixin, BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ["date", "type", "amount", "description", "tags"]
        labels = {
            "date": "Date",
            "type": "Type",
            "amount": f"Amount ({CURRENCY_SYMBOL})",
            "description": "Description",
            "tags": "Tags",
        }
        widgets = {
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "placeholder": "0.00"}),
            "description": forms.TextInput(attrs={"placeholder": "e.g. Market"}),
        }
        help_texts = {
            "amount": "Always positive; the category decides how it counts.",
            "tags": "Optional. Hold Ctrl (Cmd on Mac) to select several.",
        }
        error_messages = {
            "type": {
                "required": "Choose a type.",
            },
            "amount": {
                "required": "Enter an amount.",
                "invalid": "Enter a valid amount.",
                "max_decimal_places": "Amount cannot have more than 2 decimal places.",
                "max_digits": "Amount cannot have more than 10 digits.",
            },
            "date": {
                "required": "Enter a date.",
                "invalid": "Enter a valid date.",
            },
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        limit_choices_to_owner(self.fields["type"], self.owner)
        limit_choices_to_owner(self.fields["tags"], self.owner)


class TransactionDeleteForm(DisabledFieldsMixin, TransactionForm):
    pass


class TransactionFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(
        label="Search",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Description or type"}),
    )
    category = forms.ChoiceField(
        label="Category",
        required=False,
        choices=[("", "All categories"), *Category.choices],
    )
    tag = forms.ModelChoiceField(
        label="Tag",
        required=False,
        queryset=Tag.objects.all(),
        empty_label="All tags",
    )
    start = forms.DateField(
        label="Start",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    end = forms.DateField(
        label="End",
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    sort = forms.ChoiceField(
        label="Sort",
        required=False,
        choices=TransactionSort.choices,
    )
    per_page = forms.TypedChoiceField(
        label="Per page",
        required=False,
        choices=TransactionPageSize.choices,
        coerce=int,
        empty_value=TransactionPageSize.TEN,  # pyright: ignore[reportArgumentType]
    )

    def __init__(self, *args: Any, owner: AbstractBaseUser, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        limit_choices_to_owner(self.fields["tag"], owner)

    def clean(self) -> dict[str, object]:
        cleaned_data = super().clean()
        start = cleaned_data.get("start")
        end = cleaned_data.get("end")
        if start and end and start > end:
            raise ValidationError("Start date must be on or before the end date.")
        return cleaned_data
