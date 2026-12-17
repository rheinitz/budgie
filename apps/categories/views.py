from typing import Any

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


class TypeListView(OwnerQuerysetMixin, ListView):
    object_list: QuerySet[Type]
    model = Type

    def get_queryset(self):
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


class TypeDetailView(OwnerQuerysetMixin, DetailView):
    object: Type
    model = Type

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
        transactions = transactions.filter(owner=self.owner).with_related()
        context["transactions"] = transactions
        context["total"] = transactions.total_amount()
        return context


class TypeCreateView(OwnerFormMixin, CreateView):
    model = Type
    form_class = TypeForm

    def get_initial(self) -> dict[str, Any]:
        initial = super().get_initial()
        category = self.request.GET.get("category")
        if category in Category.values:
            initial["category"] = category
        return initial


class TypeUpdateView(OwnerQuerysetMixin, OwnerFormMixin, UpdateView):
    model = Type
    form_class = TypeForm


class TypeDeleteView(OwnerDeleteView[Type]):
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
