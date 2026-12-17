from typing import Any

from django.contrib.auth.mixins import PermissionRequiredMixin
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


class TagListView(PermissionRequiredMixin, OwnerQuerysetMixin, ListView):
    permission_required = "tags.view_tag"
    model = Tag

    def get_queryset(self):
        if not self.request.user.has_perm("transactions.view_transaction"):
            return super().get_queryset()
        own_transactions = Q(transactions__owner=self.owner)
        return super().get_queryset().annotate(
            transaction_count=Count("transactions", filter=own_transactions)
        )


class TagDetailView(PermissionRequiredMixin, OwnerQuerysetMixin, DetailView):
    permission_required = "tags.view_tag"
    object: Tag
    model = Tag

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        if self.request.user.has_perm("transactions.view_transaction"):
            transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
            transactions = transactions.filter(owner=self.owner).with_related()
            context["transactions"] = transactions
            context["totals"] = transactions.totals()
        return context


class TagCreateView(PermissionRequiredMixin, OwnerFormMixin, CreateView):
    permission_required = "tags.add_tag"
    model = Tag
    form_class = TagForm


class TagUpdateView(
    PermissionRequiredMixin, OwnerQuerysetMixin, OwnerFormMixin, UpdateView
):
    permission_required = "tags.change_tag"
    model = Tag
    form_class = TagForm


class TagDeleteView(PermissionRequiredMixin, OwnerDeleteView[Tag]):
    permission_required = "tags.delete_tag"
    model = Tag
    form_class = TagDeleteForm
    success_url = reverse_lazy("tags:list")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        transactions = self.object.transactions  # pyright: ignore[reportAttributeAccessIssue]
        context["transaction_count"] = transactions.filter(owner=self.owner).count()
        return context
