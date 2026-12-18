from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

from apps.common.models import OwnedMixin, TimeStampMixin
from apps.tags.choices import TagColor


class Tag(OwnedMixin, TimeStampMixin):
    name = models.CharField(
        max_length=30,
        validators=[
            MinLengthValidator(2),
            RegexValidator(
                regex=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
                message='Use lowercase letters, digits and single hyphens, e.g. "summer-trip".',
            ),
        ],
    )
    color = models.CharField(
        max_length=20,
        choices=TagColor.choices,
        default=TagColor.SECONDARY,
    )

    class Meta(OwnedMixin.Meta, TimeStampMixin.Meta):
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "owner",
                Lower("name"),
                name="tags_tag_owner_name_ci_unique",
                violation_error_message="This tag already exists.",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if not self.owner_id or not self.name:
            return

        others = Tag.objects.filter(owner_id=self.owner_id, name__iexact=self.name)
        if others.exclude(pk=self.pk).exists():
            raise ValidationError({"name": "This tag already exists."})

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("tags:detail", kwargs={"pk": self.pk})
