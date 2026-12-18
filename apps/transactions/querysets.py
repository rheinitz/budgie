from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any, Self

from django.db import models
from django.db.models import Q, Sum

from apps.categories.choices import Category
from apps.transactions.totals import CategoryTotals
from apps.tags.models import Tag


class TransactionQuerySet(models.QuerySet):
    def for_month(self, year: int, month: int) -> Self:
        return self.filter(date__year=year, date__month=month)

    def with_related(self) -> Self:
        return self.select_related("type").prefetch_related("tags")

    def search(self, text: str) -> Self:
        if not text:
            return self
        return self.filter(
            Q(description__icontains=text) | Q(type__name__icontains=text)
        )

    def in_category(self, category: str) -> Self:
        if not category:
            return self
        return self.filter(type__category=category)

    def with_tag(self, tag: Tag | None) -> Self:
        if not tag:
            return self
        return self.filter(tags=tag)

    def between(self, start: date | None, end: date | None) -> Self:
        if start:
            self = self.filter(date__gte=start)
        if end:
            self = self.filter(date__lte=end)
        return self

    def apply_filters(self, filters: Mapping[str, Any]) -> Self:
        """Apply the list page's filters, given as cleaned values by name.

        Missing names mean no filter, so the list page, the API and exports
        all follow the same rules.
        """
        return (
            self.search(filters.get("q", ""))
            .in_category(filters.get("category", ""))
            .with_tag(filters.get("tag"))
            .between(filters.get("start"), filters.get("end"))
            .order_by(filters.get("sort") or "-date", "-pk")
        )

    def totals_by_category(self) -> dict[str, Decimal]:
        grouped = (
            self.order_by()
            .values("type__category")
            .annotate(total=Sum("amount"))
        )
        totals = {category.value: Decimal("0.00") for category in Category}
        for row in grouped:
            totals[row["type__category"]] = row["total"]
        return totals

    def totals(self) -> CategoryTotals:
        return CategoryTotals(self.totals_by_category())

    def total_amount(self) -> Decimal:
        total = self.aggregate(Sum("amount"))["amount__sum"]
        if total is None:
            return Decimal("0.00")
        return total
