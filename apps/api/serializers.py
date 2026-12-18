from django.contrib.auth import authenticate
from django.core.exceptions import ImproperlyConfigured
from rest_framework import serializers

from apps.categories.choices import Category
from apps.categories.models import Type
from apps.tags.models import Tag
from apps.transactions.choices import TransactionSort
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
