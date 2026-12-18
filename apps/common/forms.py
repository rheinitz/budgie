from typing import Any

from django import forms
from django.contrib.auth.base_user import AbstractBaseUser

from apps.common.models import OwnedMixin


class BootstrapFormMixin:
    fields: dict[str, forms.Field]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                widget_class = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                widget_class = "form-select"
            else:
                widget_class = "form-control"
            current_class = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{current_class} {widget_class}".strip()


class OwnedFormMixin:
    instance: OwnedMixin

    def __init__(self, *args: Any, owner: AbstractBaseUser, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.owner = owner
        self.instance.owner = owner


class DisabledFieldsMixin:
    fields: dict[str, forms.Field]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.disabled = True
