from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

from apps.categories.choices import Category
from apps.common.models import OwnedMixin, TimeStampMixin


class Type(OwnedMixin, TimeStampMixin):
    if TYPE_CHECKING:
        def get_category_display(self) -> str: ...

    category = models.CharField(max_length=20, choices=Category.choices)
    name = models.CharField(
        max_length=40,
        validators=[
            MinLengthValidator(2, message="Name must be at least 2 characters."),
        ],
    )

    class Meta(OwnedMixin.Meta, TimeStampMixin.Meta):
        ordering = ["category", "name"]
        constraints = [
            models.UniqueConstraint(
                "owner",
                "category",
                Lower("name"),
                name="categories_type_owner_category_name_ci_unique",
                violation_error_message="A type with this name already exists.",
            ),
        ]
        verbose_name = "type"
        verbose_name_plural = "types"

    def __str__(self) -> str:
        return f"{self.get_category_display()} - {self.name}"

    def clean(self) -> None:
        super().clean()
        if not self.owner_id or not self.category or not self.name:
            return

        others = Type.objects.filter(
            owner_id=self.owner_id,
            category=self.category,
            name__iexact=self.name,
        ).exclude(pk=self.pk)
        if others.exists():
            raise ValidationError(
                {
                    "name": (
                        "A type with this name already exists in "
                        f"{self.get_category_display()}."
                    ),
                }
            )

    @property
    def category_choice(self) -> Category:
        return Category(self.category)

    def get_absolute_url(self) -> str:
        return reverse("types:detail", kwargs={"pk": self.pk})
