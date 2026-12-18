from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import Role
from apps.reports.choices import ExportStatus
from apps.reports.constants import EXPORT_MAX_ACTIVE
from apps.reports.models import Export
from apps.reports.tasks import export_transactions
from apps.tags.models import Tag

PASSWORD = "a long and unusual passphrase"


def create_user(email: str, role: Role | None = None, **extra) -> User:
    user = User.objects.create_user(email, PASSWORD, **extra)
    if role:
        user.groups.set([Group.objects.get(name=role)])
    return user


class ExportViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user("member@example.com")
        cls.other = create_user("other@example.com")
        cls.read_only = create_user("readonly@example.com", Role.READ_ONLY_MEMBERS)
        cls.support = create_user("support@example.com", Role.SUPPORT, is_staff=True)
        cls.auditor = create_user("auditor@example.com", Role.AUDITORS, is_staff=True)
        tag = Tag.objects.filter(owner=cls.user).first()
        foreign_tag = Tag.objects.filter(owner=cls.other).first()
        assert tag is not None and foreign_tag is not None
        cls.tag = tag
        cls.foreign_tag = foreign_tag
        cls.create_url = reverse("reports:export_create")

    def setUp(self):
        self.client.force_login(self.user)
        patcher = patch.object(export_transactions, "apply_async")
        self.apply_async = patcher.start()
        self.addCleanup(patcher.stop)

    def ready_export(self, owner=None) -> Export:
        export = Export.objects.create(owner=owner or self.user, status=ExportStatus.READY)
        Export.objects.filter(pk=export.pk).update(file=f"{export.pk}.csv")
        export.refresh_from_db()
        return export

    def test_create_stores_clean_filters_and_enqueues_after_commit(self):
        with self.captureOnCommitCallbacks(execute=False) as callbacks:  # pyright: ignore[reportAttributeAccessIssue]
            response = self.client.post(self.create_url, {
                "q": "market", "category": "expense", "tag": self.tag.pk,
                "start": "2026-11-01", "end": "", "sort": "-amount",
                "per_page": "50", "page": "2",
            })

        export = Export.objects.get()
        self.assertRedirects(response, export.get_absolute_url())
        self.assertEqual(export.filters, {
            "q": "market", "category": "expense", "tag": self.tag.pk,
            "start": "2026-11-01", "sort": "-amount",
        })
        self.assertEqual(export.status, ExportStatus.PENDING)
        self.assertTrue(export.task_id)
        self.apply_async.assert_not_called()

        for callback in callbacks:
            callback()
        self.apply_async.assert_called_once_with(args=[str(export.pk)], task_id=export.task_id)

    def test_invalid_filters_create_nothing(self):
        response = self.client.post(self.create_url, {"tag": self.foreign_tag.pk})

        self.assertRedirects(response, reverse("transactions:list"))
        self.assertFalse(Export.objects.exists())

    def test_active_export_limit(self):
        for _ in range(EXPORT_MAX_ACTIVE):
            Export.objects.create(owner=self.user)
        Export.objects.create(owner=self.user, status=ExportStatus.READY)

        response = self.client.post(self.create_url, follow=True)

        self.assertRedirects(response, reverse("reports:export_list"))
        self.assertContains(response, f"You already have {EXPORT_MAX_ACTIVE} exports in progress")
        self.assertEqual(Export.objects.count(), EXPORT_MAX_ACTIVE + 1)

    def test_create_accepts_only_post(self):
        self.assertEqual(self.client.get(self.create_url).status_code, 405)

    def test_list_shows_only_own_exports(self):
        own = Export.objects.create(owner=self.user)
        foreign = Export.objects.create(owner=self.other)

        response = self.client.get(reverse("reports:export_list"))

        self.assertEqual(list(response.context["exports"]), [own])
        self.assertNotContains(response, str(foreign.pk))

    def test_other_users_exports_are_not_found(self):
        foreign = self.ready_export(owner=self.other)

        for name in ("export_detail", "export_download", "export_status"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"reports:{name}", args=[foreign.pk]))
                self.assertEqual(response.status_code, 404)

    def test_role_permissions(self):
        export = Export.objects.create(owner=self.support)
        cases = [
            (self.read_only, "post", self.create_url, 302),
            (self.read_only, "get", reverse("reports:export_list"), 200),
            (self.auditor, "get", reverse("reports:export_list"), 200),
            (self.auditor, "post", self.create_url, 403),
            (self.support, "get", reverse("reports:export_list"), 403),
            (self.support, "post", self.create_url, 403),
            (self.support, "get", reverse("reports:export_detail", args=[export.pk]), 403),
            (self.support, "get", reverse("reports:export_download", args=[export.pk]), 403),
        ]
        for user, method, url, status in cases:
            with self.subTest(user=user.email, method=method, url=url):
                self.client.force_login(user)
                self.assertEqual(getattr(self.client, method)(url).status_code, status)

    def test_download_hands_the_file_to_nginx(self):
        export = self.ready_export()

        response = self.client.get(reverse("reports:export_download", args=[export.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")
        self.assertEqual(response["X-Accel-Redirect"], f"/protected/exports/{export.pk}.csv")
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertEqual(
            response["Content-Disposition"],
            f'attachment; filename="budgie-transactions-{export.created_at:%Y-%m-%d}.csv"',
        )
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_download_of_an_unfinished_export_is_not_found(self):
        export = Export.objects.create(owner=self.user)

        response = self.client.get(reverse("reports:export_download", args=[export.pk]))

        self.assertEqual(response.status_code, 404)

    def test_detail_polls_while_active_and_offers_the_file_when_ready(self):
        active = Export.objects.create(owner=self.user, filters={"category": "expense"})
        response = self.client.get(active.get_absolute_url())
        self.assertContains(response, '<noscript><meta http-equiv="refresh" content="3"></noscript>', html=True)
        self.assertContains(response, "js/export_status.js")
        self.assertContains(response, reverse("reports:export_status", args=[active.pk]))
        self.assertContains(response, "Category: Expense")
        self.assertNotContains(response, "Download CSV")

        ready = self.ready_export()
        response = self.client.get(ready.get_absolute_url())
        self.assertNotContains(response, "export_status.js")
        self.assertNotContains(response, "http-equiv")
        self.assertContains(response, reverse("reports:export_download", args=[ready.pk]))


class TransactionListExportFormTests(TestCase):
    def test_hidden_inputs_carry_the_valid_filters_without_paging(self):
        user = create_user("list@example.com")
        self.client.force_login(user)

        response = self.client.get(reverse("transactions:list"), {
            "category": "expense", "start": date(2026, 1, 1).isoformat(),
            "per_page": "20", "page": "1",
        })

        self.assertContains(response, 'action="/reports/exports/new/"')
        self.assertContains(response, 'form="export-form"')
        self.assertContains(response, '<input type="hidden" name="category" value="expense">', html=True)
        self.assertContains(response, '<input type="hidden" name="start" value="2026-01-01">', html=True)
        self.assertNotContains(response, 'type="hidden" name="per_page"')
        self.assertNotContains(response, 'type="hidden" name="page"')

    def test_no_export_button_without_permission(self):
        auditor = create_user("auditor@example.com", Role.AUDITORS, is_staff=True)
        self.client.force_login(auditor)

        response = self.client.get(reverse("transactions:list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "export-form")
