from django.db import models


class ExportStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"

    @property
    def badge_color(self) -> str:
        colors = {
            ExportStatus.PENDING: "secondary",
            ExportStatus.RUNNING: "info",
            ExportStatus.READY: "success",
            ExportStatus.FAILED: "danger",
        }
        return colors[self]
