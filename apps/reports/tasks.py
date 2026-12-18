import logging
from datetime import timedelta
from io import TextIOWrapper
from smtplib import SMTPException
from tempfile import TemporaryFile

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from django.core.files import File
from django.core.mail import EmailMultiAlternatives
from django.db import InterfaceError, OperationalError
from django.db.models import QuerySet
from django.template.loader import render_to_string
from django.utils import timezone

from apps.accounts.models import User
from apps.reports.choices import ExportStatus
from apps.reports.constants import EXPORT_TTL
from apps.reports.exporters import write_transactions_csv
from apps.reports.models import ACTIVE_STATUSES, Export
from apps.reports.summaries import MonthlySummary, build_summary, previous_month
from apps.transactions.forms import TransactionFilterForm
from apps.transactions.models import Transaction

logger = logging.getLogger(__name__)

EXPORT_TIMEOUT_ERROR = "The export took too long. Try a narrower filter."
EXPORT_FAILED_ERROR = "The export failed. Please try again."

SUMMARY_PERMISSION = "transactions.view_transaction"
# Longer than a month, so a key outlives every retry and repeated run.
SUMMARY_KEY_TIMEOUT = int(timedelta(days=40).total_seconds())


@shared_task(
    bind=True,
    autoretry_for=(OperationalError, InterfaceError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def export_transactions(self, export_id: str) -> None:
    """Write the export's transactions to a CSV file in private storage."""
    # Pending, or running after a crash or retry. Ready and failed exports are
    # final, so a second delivery of the same task does nothing.
    claimed = Export.objects.filter(pk=export_id, status__in=ACTIVE_STATUSES).update(
        status=ExportStatus.RUNNING, started_at=timezone.now()
    )
    if not claimed:
        return

    export = Export.objects.select_related("owner").get(pk=export_id)
    try:
        write_export(export)
    except SoftTimeLimitExceeded:
        logger.exception("Export %s exceeded its time limit", export_id)
        mark_failed(export, EXPORT_TIMEOUT_ERROR)
    except (OperationalError, InterfaceError):
        if self.request.retries < self.max_retries:
            raise
        logger.exception("Export %s failed after %s retries", export_id, self.max_retries)
        mark_failed(export, EXPORT_FAILED_ERROR)
    except Exception:
        logger.exception("Export %s failed", export_id)
        mark_failed(export, EXPORT_FAILED_ERROR)


def write_export(export: Export) -> None:
    # The same form as the list page, so the export follows the same rules.
    # Invalid values, such as another user's tag, drop out of cleaned_data.
    form = TransactionFilterForm(export.filters, owner=export.owner)
    form.is_valid()
    # Pyright types the as_manager() manager without TransactionQuerySet's methods.
    queryset = Transaction.objects.filter(owner=export.owner).apply_filters(form.cleaned_data)  # pyright: ignore[reportAttributeAccessIssue]

    storage = export.file.storage
    name = export.file.field.generate_filename(export, f"{export.pk}.csv")
    # A crashed earlier run may have left a file behind; replace it.
    storage.delete(name)
    with TemporaryFile("w+b") as temporary:
        text = TextIOWrapper(temporary, encoding="utf-8", newline="")
        row_count = write_transactions_csv(queryset, text)
        text.flush()
        temporary.seek(0)
        saved_name = storage.save(name, File(temporary))
        text.detach()

    now = timezone.now()
    updated = Export.objects.filter(pk=export.pk).update(
        status=ExportStatus.READY,
        file=saved_name,
        row_count=row_count,
        error="",
        finished_at=now,
        expires_at=now + EXPORT_TTL,
    )
    if not updated:
        # The export was deleted while it ran.
        storage.delete(saved_name)


def mark_failed(export: Export, message: str) -> None:
    now = timezone.now()
    Export.objects.filter(pk=export.pk).update(
        status=ExportStatus.FAILED,
        error=message,
        finished_at=now,
        expires_at=now + EXPORT_TTL,
    )


@shared_task
def delete_expired_exports() -> int:
    """Delete finished exports past their expiry date, and return how many."""
    # delete() sends post_delete for every export, which removes its file.
    deleted, _ = Export.objects.filter(
        status__in=(ExportStatus.READY, ExportStatus.FAILED),
        expires_at__lt=timezone.now(),
    ).delete()
    return deleted


@shared_task
def send_monthly_summaries(year: int | None = None, month: int | None = None) -> int:
    """Queue one summary email per subscribed user, for the previous month by default."""
    if year is None or month is None:
        year, month = previous_month(timezone.localdate())
    # One task per user, so one failing address never blocks the rest.
    user_ids = list(summary_recipients().values_list("pk", flat=True))
    for user_id in user_ids:
        # Celery ships no type hints, so Pyright misreads its task proxies.
        send_monthly_summary.delay(user_id, year, month)  # pyright: ignore[reportCallIssue]
    return len(user_ids)


def summary_recipients() -> QuerySet[User]:
    # Active users who can see a budget and have not opted out.
    users = ModelBackend().with_perm(SUMMARY_PERMISSION, is_active=True)
    return users.filter(profile__monthly_summary=True)


@shared_task(
    autoretry_for=(SMTPException, ConnectionError),
    retry_backoff=True,
    max_retries=3,
)
def send_monthly_summary(user_id: int, year: int, month: int) -> bool:
    """Email one user's summary for the month, at most once. Return whether it was sent."""
    user = summary_recipients().filter(pk=user_id).select_related("profile").first()
    if user is None:
        return False
    summary = build_summary(user, year, month)
    if not summary.count:
        return False

    # A repeated run, or a second beat, finds the key and sends nothing.
    key = f"summary:{user_id}:{year}-{month:02}"
    if not cache.add(key, "sent", timeout=SUMMARY_KEY_TIMEOUT):
        return False
    try:
        summary_message(user, summary).send()
    except Exception:
        # Let the retry send it.
        cache.delete(key)
        raise
    return True


def summary_message(user: User, summary: MonthlySummary) -> EmailMultiAlternatives:
    context = {"user": user, "summary": summary}
    subject = render_to_string("reports/email/monthly_summary_subject.txt", context).strip()
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string("reports/email/monthly_summary.txt", context),
        to=[user.email],
    )
    message.attach_alternative(
        render_to_string("reports/email/monthly_summary.html", context), "text/html"
    )
    return message
