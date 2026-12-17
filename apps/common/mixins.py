from typing import TYPE_CHECKING, Any

from django.contrib.auth.base_user import AbstractBaseUser
from django.db.models import Model
from django.http import HttpRequest, HttpResponse
from django.views.generic import DeleteView
from django.views.generic.base import ContextMixin, View

from apps.common.utils import get_month_start_or_404, shift_month

if TYPE_CHECKING:
    from django.views.generic.edit import AbstractFormMixin, FormMixin

    # The stubs type FormMixin and ModelFormMixin as siblings; this is their
    # shared base, so OwnerFormMixin combines with form, create and update views.
    FormKwargsMixin = AbstractFormMixin

    # Django's DeleteView handles a form, but the stubs omit its FormMixin base.
    class FormDeleteView(FormMixin[Any], DeleteView):  # pyright: ignore[reportIncompatibleVariableOverride]
        pass
else:
    from django.views.generic.edit import FormMixin as FormKwargsMixin

    FormDeleteView = DeleteView


class OwnerMixin:
    request: HttpRequest

    @property
    def owner(self) -> AbstractBaseUser:
        user = self.request.user
        # LoginRequiredMiddleware lets only signed-in users reach these views.
        assert isinstance(user, AbstractBaseUser)
        return user


class OwnerQuerysetMixin(OwnerMixin):
    def get_queryset(self):
        queryset = super().get_queryset()  # pyright: ignore[reportAttributeAccessIssue]
        return queryset.filter(owner=self.owner)


class OwnerFormMixin(OwnerMixin, FormKwargsMixin):
    def get_form_kwargs(self) -> dict[str, Any]:
        kwargs = super().get_form_kwargs()
        kwargs["owner"] = self.owner
        return kwargs


class OwnerDeleteView[ModelT: Model](OwnerQuerysetMixin, OwnerFormMixin, FormDeleteView):
    object: ModelT

    def get_form_kwargs(self) -> dict[str, Any]:
        # The confirmation form shows the record and skips it in uniqueness checks.
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.object
        return kwargs


class MonthMixin(ContextMixin, View):
    def dispatch(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> HttpResponse:
        self.month_start = get_month_start_or_404(kwargs["year"], kwargs["month"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["month_start"] = self.month_start
        context["previous_month"] = shift_month(self.month_start, -1)
        context["next_month"] = shift_month(self.month_start, 1)
        return context
