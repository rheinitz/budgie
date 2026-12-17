from typing import Any

from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.common.mixins import (
    OwnerDeleteView,
    OwnerFormMixin,
    OwnerQuerysetMixin,
)
from apps.tags.forms import TagDeleteForm, TagForm
from apps.tags.models import Tag


class TagListView(OwnerQuerysetMixin, ListView):
    model = Tag

    def get_queryset(self):
        own_transactions = Q(transactions__owner=self.owner)
        return super().get_queryset().annotate(
            transaction_count=Count("transactions", filter=own_transactions)
        )


class TagDetailView(OwnerQuerysetMixin, DetailView):
    object: Tag
    model = Tag

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
        transactions = transactions.filter(owner=self.owner).with_related()
        context["transactions"] = transactions
        context["totals"] = transactions.totals()
        return context


class TagCreateView(OwnerFormMixin, CreateView):
    model = Tag
    form_class = TagForm


class TagUpdateView(OwnerQuerysetMixin, OwnerFormMixin, UpdateView):
    model = Tag
    form_class = TagForm


class TagDeleteView(OwnerDeleteView[Tag]):
    model = Tag
    form_class = TagDeleteForm
    success_url = reverse_lazy("tags:list")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
        context["transaction_count"] = transactions.filter(owner=self.owner).count()
        return context
