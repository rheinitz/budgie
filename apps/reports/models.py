from uuid import uuid4

from django.db import models
from django.urls import reverse

from apps.common.models import OwnedMixin, TimeStampMixin
from apps.reports.choices import ExportStatus
from apps.reports.storage import export_upload_to, get_export_storage

ACTIVE_STATUSES = (ExportStatus.PENDING, ExportStatus.RUNNING)


class Export(OwnedMixin, TimeStampMixin):
    # Random IDs, so export URLs cannot be guessed.
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    status = models.CharField(
        max_length=10,
        choices=ExportStatus.choices,
        default=ExportStatus.PENDING,
    )
    # The list page's filter names: q, category, tag, start, end and sort.
    filters = models.JSONField(default=dict, blank=True)
    file = models.FileField(
        storage=get_export_storage,
        upload_to=export_upload_to,
        blank=True,
    )
    row_count = models.PositiveIntegerField(null=True, blank=True)
    # Safe to show users; tracebacks stay in the worker logs.
    error = models.CharField(max_length=200, blank=True)
    task_id = models.CharField(max_length=36, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta(OwnedMixin.Meta, TimeStampMixin.Meta):
        ordering = ["-created_at"]
        verbose_name = "export"
        verbose_name_plural = "exports"
        indexes = [
            models.Index(fields=["status", "expires_at"], name="reports_export_status_expiry"),
        ]

    def __str__(self) -> str:
        return f"Export {self.pk} ({self.status_choice.label})"

    @property
    def status_choice(self) -> ExportStatus:
        return ExportStatus(self.status)

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def is_ready(self) -> bool:
        return self.status == ExportStatus.READY

    @property
    def download_filename(self) -> str:
        return f"budgie-transactions-{self.created_at:%Y-%m-%d}.csv"

    def get_absolute_url(self) -> str:
        return reverse("reports:export_detail", args=[self.pk])
