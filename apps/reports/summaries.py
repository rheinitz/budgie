from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser
from django.urls import reverse

from apps.transactions.models import Transaction
from apps.transactions.totals import CategoryTotals


@dataclass(frozen=True)
class MonthlySummary:
    month_start: date
    count: int
    totals: CategoryTotals
    month_url: str
    profile_url: str


def previous_month(today: date) -> tuple[int, int]:
    last_day = today.replace(day=1) - timedelta(days=1)
    return last_day.year, last_day.month


def absolute_url(path: str) -> str:
    return f"{settings.SITE_URL}{path}"


def build_summary(user: AbstractBaseUser, year: int, month: int) -> MonthlySummary:
    # Pyright types the as_manager() manager without TransactionQuerySet's methods.
    transactions = Transaction.objects.filter(owner=user).for_month(year, month)  # pyright: ignore[reportAttributeAccessIssue]
    return MonthlySummary(
        month_start=date(year, month, 1),
        count=transactions.count(),
        totals=transactions.totals(),
        month_url=absolute_url(reverse("transactions:month", args=[year, month])),
        profile_url=absolute_url(reverse("accounts:profile")),
    )
