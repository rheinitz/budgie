import asyncio
from time import monotonic
from typing import Any

from asgiref.sync import sync_to_async
from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import aget_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import DetailView, ListView

from apps.common.mixins import OwnerMixin, OwnerQuerysetMixin
from apps.reports.choices import ExportStatus
from apps.reports.downloads import accel_response
from apps.reports.models import Export
from apps.reports.services import ExportLimitReached, request_export
from apps.transactions.forms import FILTER_NAMES, TransactionFilterForm, filter_values

# Below Gunicorn's and nginx's timeouts, so a long poll always gets an answer.
MAX_STATUS_WAIT = 25
STATUS_POLL_INTERVAL = 1


class ExportCreateView(PermissionRequiredMixin, OwnerMixin, View):
    permission_required = "reports.add_export"
    http_method_names = ["post"]

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        form = TransactionFilterForm(request.POST, owner=self.owner)
        if not form.is_valid():
            messages.error(request, "The export filters are not valid. Check them and try again.")
            return redirect("transactions:list")
        try:
            export = request_export(self.owner, filter_values(form.cleaned_data))
        except ExportLimitReached as error:
            messages.error(request, str(error))
            return redirect("reports:export_list")
        messages.success(request, "Your export has started.")
        return redirect(export)


class ExportListView(PermissionRequiredMixin, OwnerQuerysetMixin, ListView):
    permission_required = "reports.view_export"
    model = Export
    paginate_by = 20
    context_object_name = "exports"


class ExportDetailView(PermissionRequiredMixin, OwnerQuerysetMixin, DetailView):
    permission_required = "reports.view_export"
    model = Export
    context_object_name = "export"
    object: Export

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["filter_items"] = describe_filters(self.object.filters, self.owner)
        return context


def describe_filters(filters: dict[str, Any], owner) -> list[tuple[str, str]]:
    """Label and readable value of each stored filter, as the list page shows them."""
    form = TransactionFilterForm(filters, owner=owner)
    form.is_valid()
    items = []
    for name in FILTER_NAMES:
        if name not in filters:
            continue
        field = form.fields[name]
        value = form.cleaned_data.get(name)
        if value in (None, ""):
            continue
        if isinstance(field, forms.ModelChoiceField):
            text = str(value)
        elif isinstance(field, forms.ChoiceField):
            text = str(dict(field.widget.choices).get(value, value))
        else:
            text = str(value)
        items.append((str(field.label), text))
    return items


@method_decorator(never_cache, name="dispatch")
class ExportDownloadView(PermissionRequiredMixin, OwnerQuerysetMixin, DetailView):
    permission_required = "reports.view_export"
    model = Export
    object: Export

    def get_queryset(self):
        return super().get_queryset().filter(status=ExportStatus.READY)

    def render_to_response(self, context: dict[str, Any], **response_kwargs: Any) -> HttpResponse:
        return accel_response(self.object)


def parse_wait(value: str) -> int:
    """Seconds to wait, clamped to 0..MAX_STATUS_WAIT; anything invalid means 0."""
    try:
        wait = int(value)
    except ValueError:
        return 0
    return min(max(wait, 0), MAX_STATUS_WAIT)


@sync_to_async
def release_database_connection() -> None:
    # Return the connection to the pool between polls, so a waiting request
    # never holds one. Inside a transaction, such as a test, keep it open.
    if not connection.in_atomic_block:
        connection.close()


@require_GET
@never_cache
async def export_status(request: HttpRequest, pk: str) -> JsonResponse:
    """Answer when the export is no longer active, or after ?wait= seconds.

    Under ASGI, a request that awaits asyncio.sleep() holds no thread, so many
    open polls cost almost nothing while the worker builds the file.
    """
    user = await request.auser()
    # Pylance's bundled Django stubs omit AnonymousUser.ahas_perm().
    if not await user.ahas_perm("reports.view_export"):  # pyright: ignore[reportAttributeAccessIssue]
        raise PermissionDenied

    wait = parse_wait(request.GET.get("wait", ""))
    deadline = monotonic() + wait
    while True:
        export = await aget_object_or_404(Export, pk=pk, owner=user)
        if not export.is_active or monotonic() >= deadline:
            break
        await release_database_connection()
        await asyncio.sleep(STATUS_POLL_INTERVAL)

    return JsonResponse({
        "status": export.status,
        "row_count": export.row_count,
        "error": export.error,
        "download_url": (
            reverse("reports:export_download", args=[export.pk]) if export.is_ready else None
        ),
    })
