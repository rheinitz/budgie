from datetime import date
from typing import cast

# Pylance's bundled Django stubs omit this decorator.
from django.contrib.auth.decorators import login_not_required  # pyright: ignore[reportAttributeAccessIssue]
from django.utils.cache import add_never_cache_headers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from apps.api.mixins import ApiLoginNotRequiredMixin, BudgetApiMixin
from apps.api.serializers import (
    ExportSerializer,
    MonthSummarySerializer,
    TagSerializer,
    TokenRequestSerializer,
    TokenResponseSerializer,
    TransactionQuerySerializer,
    TransactionSerializer,
    TypeSerializer,
)
from apps.categories.models import Type
from apps.common.utils import get_month_start_or_404, shift_month
from apps.reports.choices import ExportStatus
from apps.reports.downloads import accel_response
from apps.reports.models import Export
from apps.reports.services import ExportLimitReached, request_export
from apps.tags.models import Tag
from apps.transactions.models import Transaction


@extend_schema(responses={200: dict})
@login_not_required
@api_view(["GET"])
def api_root(request):
    today = date.today()
    return Response({
        "types": reverse("api:type-list", request=request),
        "tags": reverse("api:tag-list", request=request),
        "transactions": reverse("api:transaction-list", request=request),
        "summary": reverse(
            "api:summary", kwargs={"year": today.year, "month": today.month}, request=request
        ),
        "exports": reverse("api:export-list", request=request),
        "token": reverse("api:token", request=request),
    })


class TypeListView(BudgetApiMixin, generics.ListAPIView):
    queryset = Type.objects.all()
    serializer_class = TypeSerializer
    pagination_class = None

    @extend_schema(parameters=[OpenApiParameter("category", str, OpenApiParameter.QUERY)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset()
        category = cast(Request, self.request).query_params.get("category")
        return queryset.filter(category=category) if category else queryset


class TypeDetailView(BudgetApiMixin, generics.RetrieveAPIView):
    queryset = Type.objects.all()
    serializer_class = TypeSerializer


class TagListView(BudgetApiMixin, generics.ListAPIView):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    pagination_class = None


class TagDetailView(BudgetApiMixin, generics.RetrieveAPIView):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer


class TransactionListCreateView(BudgetApiMixin, generics.ListCreateAPIView):
    queryset = Transaction.objects.all()
    serializer_class = TransactionSerializer

    @extend_schema(parameters=[TransactionQuerySerializer])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset().with_related()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        filters = TransactionQuerySerializer(
            data=cast(Request, self.request).query_params, context={"request": self.request}
        )
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        assert isinstance(values, dict)
        return queryset.apply_filters(values)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class TransactionDetailView(BudgetApiMixin, generics.RetrieveUpdateDestroyAPIView):
    queryset = Transaction.objects.with_related()  # pyright: ignore[reportAttributeAccessIssue]
    serializer_class = TransactionSerializer


class MonthSummaryView(BudgetApiMixin, generics.GenericAPIView):
    queryset = Transaction.objects.all()
    serializer_class = MonthSummarySerializer

    @extend_schema(responses=MonthSummarySerializer)
    def get(self, request, year, month):
        month_start = get_month_start_or_404(year, month)
        queryset = self.get_queryset().for_month(year, month)
        totals = queryset.totals()

        def link(offset):
            if (year, month, offset) in ((1, 1, -1), (9999, 12, 1)):
                return None
            other = shift_month(month_start, offset)
            return reverse(
                "api:summary",
                kwargs={"year": other.year, "month": other.month},
                request=request,
            )

        data = {
            "year": year,
            "month": month,
            "count": queryset.count(),
            "income": totals.income,
            "expenses": totals.expenses,
            "savings": totals.savings,
            "investments": totals.investments,
            "net": totals.net,
            "savings_rate": totals.savings_rate,
            "previous": link(-1),
            "next": link(1),
        }
        return Response(MonthSummarySerializer(data).data)


class ExportListCreateView(BudgetApiMixin, generics.ListCreateAPIView):
    queryset = Export.objects.all()
    serializer_class = ExportSerializer
    throttle_scope = "exports"

    def get_throttles(self):
        throttles = super().get_throttles()
        # Only requesting an export counts against the hourly limit.
        if self.request.method == "POST":
            throttles.append(ScopedRateThrottle())
        return throttles

    @extend_schema(
        responses={
            202: ExportSerializer,
            409: OpenApiResponse(description="Too many exports are already in progress."),
        },
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            export = request_export(request.user, serializer.validated_data["filters"])
        except ExportLimitReached as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        data = self.get_serializer(export).data
        # 202: the worker builds the file later; poll the Location for its status.
        return Response(data, status=status.HTTP_202_ACCEPTED, headers={"Location": data["url"]})


class ExportDetailView(BudgetApiMixin, generics.RetrieveAPIView):
    queryset = Export.objects.all()
    serializer_class = ExportSerializer


class ExportDownloadView(BudgetApiMixin, generics.GenericAPIView):
    queryset = Export.objects.filter(status=ExportStatus.READY)
    serializer_class = ExportSerializer

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        response = accel_response(self.get_object())
        add_never_cache_headers(response)
        return response


class AuthTokenView(ApiLoginNotRequiredMixin, APIView):
    throttle_classes = [AnonRateThrottle, ScopedRateThrottle]
    throttle_scope = "token"

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "POST" else [IsAuthenticated()]

    @extend_schema(request=TokenRequestSerializer, responses=TokenResponseSerializer)
    def post(self, request):
        serializer = TokenRequestSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        assert isinstance(values, dict)
        token, _ = Token.objects.get_or_create(user=values["user"])
        return Response({"token": token.key})

    @extend_schema(request=None, responses={204: None})
    def delete(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
