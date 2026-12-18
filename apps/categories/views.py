from typing import Any

from django.contrib.auth.mixins import PermissionRequiredMixin
from django.db.models import Count, Q, QuerySet, RestrictedError
from django.http import HttpResponse
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.categories.choices import Category
from apps.categories.forms import TypeDeleteForm, TypeForm
from apps.categories.models import Type
from apps.common.mixins import (
    OwnerDeleteView,
    OwnerFormMixin,
    OwnerQuerysetMixin,
)


class TypeListView(PermissionRequiredMixin, OwnerQuerysetMixin, ListView):
    permission_required = "categories.view_type"
    object_list: QuerySet[Type]
    model = Type

    def get_queryset(self):
        if not self.request.user.has_perm("transactions.view_transaction"):
            return super().get_queryset()
        own_transactions = Q(transactions__owner=self.owner)
        return super().get_queryset().annotate(
            transaction_count=Count("transactions", filter=own_transactions)
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)

        grouped = {}
        for category in Category:
            grouped[category] = []

        for budget_type in self.object_list:
            grouped[budget_type.category_choice].append(budget_type)

        context["category_groups"] = grouped
        return context


class TypeDetailView(PermissionRequiredMixin, OwnerQuerysetMixin, DetailView):
    permission_required = "categories.view_type"
    object: Type
    model = Type

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        if self.request.user.has_perm("transactions.view_transaction"):
            transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
            transactions = transactions.filter(owner=self.owner).with_related()
            context["transactions"] = transactions
            context["total"] = transactions.total_amount()
        return context


class TypeCreateView(PermissionRequiredMixin, OwnerFormMixin, CreateView):
    permission_required = "categories.add_type"
    model = Type
    form_class = TypeForm

    def get_initial(self) -> dict[str, Any]:
        initial = super().get_initial()
        category = self.request.GET.get("category")
        if category in Category.values:
            initial["category"] = category
        return initial


class TypeUpdateView(
    PermissionRequiredMixin, OwnerQuerysetMixin, OwnerFormMixin, UpdateView
):
    permission_required = "categories.change_type"
    model = Type
    form_class = TypeForm


class TypeDeleteView(PermissionRequiredMixin, OwnerDeleteView[Type]):
    permission_required = "categories.delete_type"
    model = Type
    form_class = TypeDeleteForm
    success_url = reverse_lazy("types:list")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
        context["has_transactions"] = transactions.filter(owner=self.owner).exists()
        return context

    def form_valid(self, form: TypeDeleteForm) -> HttpResponse:
        try:
            return super().form_valid(form)
        except RestrictedError:
            context = self.get_context_data(
                form=form,
                delete_error="This type was not deleted because it has transactions.",
            )
            return self.render_to_response(context)
