from django.contrib.auth import authenticate
from django.core.exceptions import ImproperlyConfigured
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.reverse import reverse

from apps.categories.choices import Category
from apps.categories.models import Type
from apps.reports.models import Export
from apps.tags.models import Tag
from apps.transactions.choices import TransactionSort
from apps.transactions.forms import FILTER_NAMES, filter_values
from apps.transactions.models import Transaction


class OwnedPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        queryset = super().get_queryset()
        if queryset is None:
            raise ImproperlyConfigured("OwnedPrimaryKeyRelatedField requires a queryset.")
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return queryset.none()
        return queryset.filter(owner=request.user)


class TypeSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Type
        fields = ("id", "category", "category_label", "name")
        read_only_fields = fields


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ("id", "name", "color")
        read_only_fields = fields


class TransactionSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="api:transaction-detail")
    type = OwnedPrimaryKeyRelatedField(queryset=Type.objects.all())
    type_name = serializers.CharField(source="type.name", read_only=True)
    category = serializers.CharField(source="type.category", read_only=True)
    tags = OwnedPrimaryKeyRelatedField(queryset=Tag.objects.all(), many=True, required=False)

    class Meta:
        model = Transaction
        fields = (
            "id", "url", "date", "amount", "description", "type", "type_name",
            "category", "tags", "created_at", "updated_at",
        )
        read_only_fields = ("id", "url", "type_name", "category", "created_at", "updated_at")


class TransactionQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)
    category = serializers.ChoiceField(choices=Category.choices, required=False)
    tag = OwnedPrimaryKeyRelatedField(queryset=Tag.objects.all(), required=False)
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)
    sort = serializers.ChoiceField(choices=TransactionSort.choices, required=False)

    def validate(self, attrs):
        if attrs.get("start") and attrs.get("end") and attrs["start"] > attrs["end"]:
            raise serializers.ValidationError("Start date must be on or before the end date.")
        return attrs


class MonthSummarySerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    count = serializers.IntegerField()
    income = serializers.DecimalField(max_digits=None, decimal_places=2)
    expenses = serializers.DecimalField(max_digits=None, decimal_places=2)
    savings = serializers.DecimalField(max_digits=None, decimal_places=2)
    investments = serializers.DecimalField(max_digits=None, decimal_places=2)
    net = serializers.DecimalField(max_digits=None, decimal_places=2)
    savings_rate = serializers.DecimalField(max_digits=None, decimal_places=1, allow_null=True)
    previous = serializers.URLField(allow_null=True)
    next = serializers.URLField(allow_null=True)


class TokenRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            email=attrs["email"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError("Unable to log in with the provided credentials.")
        attrs["user"] = user
        return attrs


class TokenResponseSerializer(serializers.Serializer):
    token = serializers.CharField()


@extend_schema_field(TransactionQuerySerializer)
class ExportFiltersField(serializers.JSONField):
    """The transaction list's filters, stored as JSON."""


class ExportSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="api:export-detail")
    filters = ExportFiltersField(required=False, default=dict)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Export
        fields = (
            "id", "url", "status", "filters", "row_count", "error", "created_at",
            "finished_at", "expires_at", "download_url",
        )
        read_only_fields = (
            "id", "url", "status", "row_count", "error", "created_at", "finished_at",
            "expires_at", "download_url",
        )

    def validate_filters(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Expected an object of filters.")
        unknown = sorted(set(value) - set(FILTER_NAMES))
        if unknown:
            raise serializers.ValidationError(f"Unknown filters: {', '.join(unknown)}.")
        # The list endpoint's rules, including tag ownership and date order.
        query = TransactionQuerySerializer(data=value, context=self.context)
        if not query.is_valid():
            raise serializers.ValidationError(query.errors)
        values = query.validated_data
        assert isinstance(values, dict)
        return filter_values(values)

    @extend_schema_field(OpenApiTypes.URI)
    def get_download_url(self, obj: Export) -> str | None:
        if not obj.is_ready:
            return None
        return reverse("api:export-download", args=[obj.pk], request=self.context.get("request"))
