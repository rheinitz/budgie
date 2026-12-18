from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.http import HttpResponse
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient, APITestCase
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.accounts.roles import Role
from apps.api.serializers import OwnedPrimaryKeyRelatedField
from apps.categories.models import Type
from apps.reports.choices import ExportStatus
from apps.reports.constants import EXPORT_MAX_ACTIVE
from apps.reports.models import Export
from apps.reports.tasks import export_transactions
from apps.tags.models import Tag
from apps.transactions.models import Transaction


PASSWORD = "a long and unusual passphrase"


class ApiTests(APITestCase):
    @property
    def api_client(self) -> APIClient:
        assert isinstance(self.client, APIClient)
        return self.client

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("api@example.com", PASSWORD)
        cls.other = User.objects.create_user("other@example.com", PASSWORD)
        cls.support = User.objects.create_user("support@example.com", PASSWORD, is_staff=True)
        cls.support.groups.add(Group.objects.get(name=Role.SUPPORT))
        cls.read_only = User.objects.create_user("readonly@example.com", PASSWORD)
        cls.read_only.groups.set([Group.objects.get(name=Role.READ_ONLY_MEMBERS)])
        cls.kind = Type.objects.get(owner=cls.user, category="expense")
        tag = Tag.objects.filter(owner=cls.user).first()
        assert tag is not None
        cls.tag = tag
        cls.foreign_type = Type.objects.get(owner=cls.other, category="expense")
        foreign_tag = Tag.objects.filter(owner=cls.other).first()
        assert foreign_tag is not None
        cls.foreign_tag = foreign_tag
        cls.today = timezone.localdate()
        cls.record = Transaction.objects.create(
            owner=cls.user, type=cls.kind, amount=Decimal("42.50"),
            description="Market", date=cls.today,
        )
        cls.record.tags.add(cls.tag)
        cls.foreign_record = Transaction.objects.create(
            owner=cls.other, type=cls.foreign_type, amount=Decimal("999.00"),
            date=cls.today,
        )

    def setUp(self):
        cache.clear()
        self.api_client.force_authenticate(self.user)

    def test_api_authentication_and_html_login_redirect(self):
        self.api_client.force_authenticate(None)
        response = self.client.get(reverse("api:root"))
        assert isinstance(response, Response)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "Token")
        html_response = self.client.get(reverse("transactions:list"))
        assert isinstance(html_response, HttpResponse)
        self.assertEqual(html_response.status_code, 302)
        self.api_client.force_authenticate(self.user)
        response = self.client.get(reverse("api:root"))
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertIn("transactions", response.data)
        self.assertIn("exports", response.data)

    def test_lookup_permissions_and_owner_isolation(self):
        response = self.client.get(reverse("api:type-list"))
        assert isinstance(response, Response)
        types = response.data
        assert isinstance(types, list)
        self.assertEqual(len(types), 4)
        response = self.client.get(reverse("api:tag-list"))
        assert isinstance(response, Response)
        assert isinstance(response.data, list)
        self.assertEqual(len(response.data), 2)
        response = self.client.get(reverse("api:type-list"), {"category": "expense"})
        assert isinstance(response, Response)
        filtered = response.data
        assert isinstance(filtered, list)
        self.assertEqual([item["name"] for item in filtered], ["Groceries"])
        for name, obj in (
            ("api:type-detail", self.foreign_type),
            ("api:tag-detail", self.foreign_tag),
            ("api:transaction-detail", self.foreign_record),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=[obj.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("api:type-list"), {}).status_code, 405)
        self.api_client.force_authenticate(self.read_only)
        self.assertEqual(self.client.get(reverse("api:type-list")).status_code, 200)
        self.assertEqual(self.client.post(reverse("api:type-list"), {}).status_code, 403)
        self.api_client.force_authenticate(self.support)
        self.assertEqual(self.client.get(reverse("api:tag-list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("api:transaction-list")).status_code, 403)

    def test_owned_related_field_requires_queryset(self):
        field = OwnedPrimaryKeyRelatedField(read_only=True)
        assert isinstance(field, OwnedPrimaryKeyRelatedField)
        with self.assertRaisesMessage(
            ImproperlyConfigured, "OwnedPrimaryKeyRelatedField requires a queryset."
        ):
            field.get_queryset()

    def test_list_pagination_and_serialized_values(self):
        response = self.client.get(reverse("api:transaction-list"), {"page_size": 1})
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["amount"], "42.50")
        self.assertEqual(item["type_name"], self.kind.name)
        self.assertEqual(item["category"], "expense")
        self.assertEqual(item["tags"], [self.tag.pk])
        self.assertNotIn("owner", item)
        self.assertEqual(
            self.client.get(reverse("api:transaction-list"), {"page": 999}).status_code, 404
        )

    def test_transaction_list_queries_do_not_grow_with_page_size(self):
        url = reverse("api:transaction-list")
        self.user.get_all_permissions()
        with CaptureQueriesContext(connection) as one:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        Transaction.objects.bulk_create([
            Transaction(owner=self.user, type=self.kind, amount=Decimal("1.00"), date=self.today)
            for _ in range(19)
        ])
        with CaptureQueriesContext(connection) as many:
            response = self.client.get(url)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertEqual(len(one), len(many))

    def test_pagination_and_filter_ordering(self):
        Transaction.objects.bulk_create([
            Transaction(
                owner=self.user, type=self.kind, amount=Decimal(index), date=self.today,
                description=f"Ordering {index}",
            )
            for index in range(1, 13)
        ])
        url = reverse("api:transaction-list")
        response = self.client.get(url, {
            "q": "Ordering", "sort": "-amount", "page_size": 5, "page": 2,
        })
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(
            [item["amount"] for item in response.data["results"]],
            ["7.00", "6.00", "5.00", "4.00", "3.00"],
        )
        self.assertIsNotNone(response.data["next"])
        self.assertIsNotNone(response.data["previous"])

    def test_transaction_filters_and_invalid_parameters(self):
        url = reverse("api:transaction-list")
        response = self.client.get(url, {
            "q": "market", "category": "expense", "tag": self.tag.pk,
            "start": self.today.isoformat(), "end": self.today.isoformat(),
            "sort": "-amount",
        })
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["count"], 1)
        for params in (
            {"tag": self.foreign_tag.pk}, {"category": "invalid"}, {"sort": "invalid"},
            {"start": "not-a-date"},
            {"start": self.today.isoformat(), "end": (self.today - timedelta(days=1)).isoformat()},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(url, params).status_code, 400)

    def test_write_ownership_validation_and_permissions(self):
        url = reverse("api:transaction-list")
        payload = {
            "type": self.kind.pk, "tags": [self.tag.pk], "amount": "7.25",
            "date": self.today.isoformat(), "owner": self.other.pk,
        }
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response["Location"], response.data["url"])
        created = Transaction.objects.get(pk=response.data["id"])
        self.assertEqual(created.owner_id, self.user.pk)
        detail = reverse("api:transaction-detail", args=[created.pk])
        response = self.client.patch(detail, {"description": "changed"}, format="json")
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["tags"], [self.tag.pk])
        self.assertEqual(self.client.put(detail, {"type": self.kind.pk}, format="json").status_code, 400)
        for changes in (
            {"type": self.foreign_type.pk}, {"tags": [self.foreign_tag.pk]},
            {"amount": "0"}, {"amount": "1.234"},
            {"date": (self.today + timedelta(days=1)).isoformat()},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post(url, {**payload, **changes}, format="json").status_code, 400)
        foreign_url = reverse("api:transaction-detail", args=[self.foreign_record.pk])
        self.assertEqual(self.client.patch(foreign_url, {"amount": "3"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(foreign_url).status_code, 404)
        self.api_client.force_authenticate(self.read_only)
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)
        self.assertEqual(self.client.patch(detail, {"amount": "2"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(detail).status_code, 403)
        self.api_client.force_authenticate(self.user)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertFalse(Transaction.objects.filter(pk=created.pk).exists())

    def test_summary_is_scoped_and_invalid_month_is_404(self):
        url = reverse("api:summary", args=[self.today.year, self.today.month])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["expenses"], "42.50")
        self.assertEqual(response.data["net"], "-42.50")
        self.assertIsNone(response.data["savings_rate"])
        empty = self.client.get(reverse("api:summary", args=[2000, 1]))
        assert isinstance(empty, Response)
        assert isinstance(empty.data, dict)
        self.assertEqual(empty.data["count"], 0)
        self.assertEqual(empty.data["income"], "0.00")
        self.assertEqual(self.client.get(reverse("api:summary", args=[2026, 13])).status_code, 404)
        self.api_client.force_authenticate(self.support)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_summary_calculates_rate_from_the_callers_records(self):
        income = Type.objects.get(owner=self.user, category="income")
        savings = Type.objects.get(owner=self.user, category="savings")
        for kind, amount in ((income, "100.00"), (savings, "25.00")):
            Transaction.objects.create(
                owner=self.user, type=kind, amount=Decimal(amount), date=self.today
            )
        response = self.client.get(
            reverse("api:summary", args=[self.today.year, self.today.month])
        )
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(response.data["income"], "100.00")
        self.assertEqual(response.data["savings"], "25.00")
        self.assertEqual(response.data["net"], "32.50")
        self.assertEqual(response.data["savings_rate"], "25.0")

    def test_token_issue_invalid_credentials_and_revoke(self):
        self.api_client.force_authenticate(None)
        url = reverse("api:token")
        response = self.client.post(url, {"email": self.user.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        token = response.data["token"]
        response = self.client.post(url, {"email": self.user.email, "password": PASSWORD})
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["token"], token)
        self.assertEqual(self.client.post(url, {"email": self.user.email, "password": "bad"}).status_code, 400)
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.assertEqual(self.client.post(url, {"email": self.user.email, "password": PASSWORD}).status_code, 400)
        self.user.is_active = True
        self.user.save(update_fields=["is_active"])
        self.api_client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get(reverse("api:transaction-list")).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(reverse("api:transaction-list")).status_code, 401)

    def test_session_post_requires_csrf(self):
        client: Client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse("api:transaction-list"), {
            "type": self.kind.pk, "amount": "2.00", "date": self.today.isoformat(),
        }, format="json")
        assert isinstance(response, HttpResponse)
        self.assertEqual(response.status_code, 403)

    def test_read_only_token_cannot_write(self):
        self.api_client.force_authenticate(None)
        response = self.client.post(
            reverse("api:token"), {"email": self.read_only.email, "password": PASSWORD}
        )
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.api_client.credentials(HTTP_AUTHORIZATION=f'Token {response.data["token"]}')
        self.assertEqual(self.client.get(reverse("api:transaction-list")).status_code, 200)
        self.assertEqual(
            self.client.post(reverse("api:transaction-list"), {}, format="json").status_code,
            403,
        )

    def test_token_throttle_and_forwarded_client_ip(self):
        self.api_client.force_authenticate(None)
        url = reverse("api:token")
        for _ in range(5):
            self.assertEqual(
                self.client.post(url, {"email": self.user.email, "password": "bad"},
                                 HTTP_X_FORWARDED_FOR="192.0.2.1").status_code,
                400,
            )
        limited = self.client.post(
            url, {"email": self.user.email, "password": "bad"},
            HTTP_X_FORWARDED_FOR="192.0.2.1",
        )
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited)
        self.assertEqual(
            self.client.post(url, {"email": self.user.email, "password": "bad"},
                             HTTP_X_FORWARDED_FOR="192.0.2.2").status_code,
            400,
        )

    def test_schema_and_swagger_are_public(self):
        self.api_client.force_authenticate(None)
        schema = self.client.get(reverse("api:schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(schema.status_code, 200)
        assert isinstance(schema, Response)
        assert isinstance(schema.data, dict)
        for path in ("/api/v1/types/", "/api/v1/tags/", "/api/v1/transactions/",
                     "/api/v1/summary/{year}/{month}/", "/api/v1/auth/token/",
                     "/api/v1/exports/", "/api/v1/exports/{id}/",
                     "/api/v1/exports/{id}/download/"):
            self.assertIn(path, schema.data["paths"])
        self.assertEqual(self.client.get(reverse("api:docs")).status_code, 200)


class ExportApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("exports@example.com", PASSWORD)
        cls.other = User.objects.create_user("other-exports@example.com", PASSWORD)
        cls.read_only = User.objects.create_user("readonly-exports@example.com", PASSWORD)
        cls.read_only.groups.set([Group.objects.get(name=Role.READ_ONLY_MEMBERS)])
        cls.support = User.objects.create_user(
            "support-exports@example.com", PASSWORD, is_staff=True
        )
        cls.support.groups.set([Group.objects.get(name=Role.SUPPORT)])
        tag = Tag.objects.filter(owner=cls.user).first()
        foreign_tag = Tag.objects.filter(owner=cls.other).first()
        assert tag is not None and foreign_tag is not None
        cls.tag = tag
        cls.foreign_tag = foreign_tag
        cls.url = reverse("api:export-list")

    @property
    def api_client(self) -> APIClient:
        assert isinstance(self.client, APIClient)
        return self.client

    def setUp(self):
        cache.clear()
        self.api_client.force_authenticate(self.user)
        patcher = patch.object(export_transactions, "apply_async")
        self.apply_async = patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, filters):
        return self.client.post(self.url, {"filters": filters}, format="json")

    def test_request_returns_202_and_enqueues_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:  # pyright: ignore[reportAttributeAccessIssue]
            response = self.post({"category": "expense", "tag": self.tag.pk, "start": "2026-11-01"})
            self.apply_async.assert_not_called()

        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.status_code, 202)
        export = Export.objects.get()
        self.assertEqual(response["Location"], response.data["url"])
        self.assertTrue(response.data["url"].endswith(f"/api/v1/exports/{export.pk}/"))
        self.assertEqual(response.data["status"], "pending")
        self.assertIsNone(response.data["download_url"])
        self.assertEqual(
            export.filters, {"category": "expense", "tag": self.tag.pk, "start": "2026-11-01"}
        )
        self.assertEqual(export.owner, self.user)
        self.assertEqual(len(callbacks), 1)
        self.apply_async.assert_called_once_with(args=[str(export.pk)], task_id=export.task_id)

    def test_filters_follow_the_list_endpoint_rules(self):
        for filters in (
            {"category": "invalid"},
            {"tag": self.foreign_tag.pk},
            {"start": "2026-11-02", "end": "2026-11-01"},
            {"page": 2},
            ["expense"],
        ):
            with self.subTest(filters=filters):
                response = self.post(filters)
                assert isinstance(response, Response)
                self.assertEqual(response.status_code, 400)
                assert isinstance(response.data, dict)
                self.assertIn("filters", response.data)
        self.assertFalse(Export.objects.exists())

    def test_empty_request_exports_everything(self):
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(Export.objects.get().filters, {})

    def test_roles_and_ownership(self):
        foreign = Export.objects.create(owner=self.other, status=ExportStatus.READY)
        for name in ("api:export-detail", "api:export-download"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=[foreign.pk])).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 200)

        self.api_client.force_authenticate(self.read_only)
        self.assertEqual(self.post({}).status_code, 202)

        self.api_client.force_authenticate(self.support)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.post({}).status_code, 403)

    def test_active_export_limit_returns_409(self):
        for _ in range(EXPORT_MAX_ACTIVE):
            Export.objects.create(owner=self.user)

        response = self.post({})

        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.status_code, 409)
        self.assertIn("exports in progress", response.data["detail"])

    def test_requests_are_throttled_but_reads_are_not(self):
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["exports"], "10/hour")
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"exports": "2/hour"}):
            statuses = []
            for _ in range(3):
                statuses.append(self.post({}).status_code)
                Export.objects.update(status=ExportStatus.READY)
            self.assertEqual(statuses, [202, 202, 429])
            self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_detail_and_download(self):
        export = Export.objects.create(owner=self.user)
        detail = reverse("api:export-detail", args=[export.pk])
        download = reverse("api:export-download", args=[export.pk])
        self.assertEqual(self.client.get(download).status_code, 404)

        Export.objects.filter(pk=export.pk).update(
            status=ExportStatus.READY, file=f"{export.pk}.csv", row_count=2
        )
        response = self.client.get(detail)
        assert isinstance(response, Response)
        assert isinstance(response.data, dict)
        self.assertEqual(response.data["row_count"], 2)
        self.assertTrue(response.data["download_url"].endswith(download))

        response = self.client.get(download)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Accel-Redirect"], f"/protected/exports/{export.pk}.csv")
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        self.assertIn("no-store", response["Cache-Control"])
