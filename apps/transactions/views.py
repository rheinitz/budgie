from datetime import date
from typing import Any

from django.contrib.auth.decorators import permission_required
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import redirect
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.categories.models import Type
from apps.common.mixins import (
    MonthMixin,
    OwnerDeleteView,
    OwnerFormMixin,
    OwnerQuerysetMixin,
)
from apps.transactions.choices import TransactionPageSize
from apps.transactions.forms import (
    TransactionDeleteForm,
    TransactionFilterForm,
    TransactionForm,
    filter_values,
)
from apps.transactions.mixins import TransactionMonthRedirectMixin
from apps.transactions.models import Transaction
from apps.transactions.querysets import TransactionQuerySet


@permission_required("transactions.view_transaction", raise_exception=True)
def current_month(request: HttpRequest) -> HttpResponseRedirect:
    today = date.today()
    return redirect("transactions:month", year=today.year, month=today.month)


class MonthTransactionsView(
    PermissionRequiredMixin, MonthMixin, OwnerQuerysetMixin, ListView
):
    permission_required = "transactions.view_transaction"
    object_list: TransactionQuerySet
    model = Transaction
    template_name = "transactions/transaction_month.html"
    context_object_name = "transactions"

    def get_queryset(self) -> TransactionQuerySet:
        return super().get_queryset().for_month(
            self.month_start.year,
            self.month_start.month,
        ).with_related()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["totals"] = self.object_list.totals()
        return context


class TransactionListView(PermissionRequiredMixin, OwnerQuerysetMixin, ListView):
    permission_required = "transactions.view_transaction"
    object_list: TransactionQuerySet
    model = Transaction
    paginate_by = 10
    context_object_name = "transactions"

    def get_paginate_by(self, queryset: QuerySet) -> int:
        per_page = self.filter_form.cleaned_data.get("per_page")
        if isinstance(per_page, int) and per_page in TransactionPageSize.values:
            return per_page
        return TransactionPageSize.TEN

    def get_queryset(self) -> TransactionQuerySet:
        data = self.request.GET.copy()
        if not data.get("per_page"):
            data["per_page"] = str(TransactionPageSize.TEN)
        self.filter_form = TransactionFilterForm(data, owner=self.owner)
        queryset = super().get_queryset().with_related()
        if not self.filter_form.is_valid():
            return queryset
        return queryset.apply_filters(self.filter_form.cleaned_data)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["totals"] = self.object_list.totals()
        # The export button sends the filters behind the list, without paging.
        context["export_filters"] = (
            filter_values(self.filter_form.cleaned_data) if self.filter_form.is_valid() else {}
        )
        return context


class TransactionCreateView(
    PermissionRequiredMixin, TransactionMonthRedirectMixin, OwnerFormMixin, CreateView
):
    permission_required = "transactions.add_transaction"
    model = Transaction
    form_class = TransactionForm

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["has_types"] = Type.objects.filter(owner=self.owner).exists()
        return context


class TransactionUpdateView(
    PermissionRequiredMixin,
    TransactionMonthRedirectMixin,
    OwnerQuerysetMixin,
    OwnerFormMixin,
    UpdateView,
):
    permission_required = "transactions.change_transaction"
    model = Transaction
    form_class = TransactionForm


class TransactionDetailView(PermissionRequiredMixin, OwnerQuerysetMixin, DetailView):
    permission_required = "transactions.view_transaction"
    model = Transaction

    def get_queryset(self) -> TransactionQuerySet:
        return super().get_queryset().with_related()


class TransactionDeleteView(
    PermissionRequiredMixin, TransactionMonthRedirectMixin, OwnerDeleteView[Transaction]
):
    permission_required = "transactions.delete_transaction"
    model = Transaction
    form_class = TransactionDeleteForm
