# Pylance's bundled Django stubs omit this decorator.
from django.contrib.auth.decorators import login_not_required  # pyright: ignore[reportAttributeAccessIssue]
from rest_framework.permissions import IsAuthenticated

from apps.api.permissions import BudgetModelPermissions, IsOwner
from apps.common.mixins import OwnerQuerysetMixin


class ApiLoginNotRequiredMixin:
    @classmethod
    def as_view(cls, **initkwargs):
        # DRF authentication and permissions, not Django's login middleware, guard API views.
        return login_not_required(super().as_view(**initkwargs))  # pyright: ignore[reportAttributeAccessIssue]


class BudgetApiMixin(ApiLoginNotRequiredMixin, OwnerQuerysetMixin):
    permission_classes = [IsAuthenticated, BudgetModelPermissions, IsOwner]
