from datetime import date
from decimal import Decimal
from io import StringIO
from smtplib import SMTPException
from unittest.mock import patch

from celery.exceptions import Retry
from celery.schedules import crontab
from django.conf import settings
from django.contrib.auth.models import Group
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings

from apps.accounts.models import Profile, User
from apps.accounts.roles import Role
from apps.categories.models import Type
from apps.reports.summaries import build_summary, previous_month
from apps.reports.tasks import send_monthly_summaries, send_monthly_summary
from apps.transactions.models import Transaction


class PreviousMonthTests(SimpleTestCase):
    def test_previous_month(self):
        self.assertEqual(previous_month(date(2026, 12, 1)), (2026, 11))
        self.assertEqual(previous_month(date(2026, 3, 31)), (2026, 2))
        self.assertEqual(previous_month(date(2026, 1, 15)), (2025, 12))


@override_settings(SITE_URL="https://budgie.test")
class MonthlySummaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("summary@example.com")
        Profile.objects.filter(user=cls.user).update(display_name="Alex")
        for category, amount in (("income", "1000.00"), ("expense", "250.00"), ("savings", "100.00")):
            Transaction.objects.create(
                owner=cls.user, type=Type.objects.get(owner=cls.user, category=category),
                amount=Decimal(amount), date=date(2026, 11, 10),
            )
        # Outside the month: never counted.
        Transaction.objects.create(
            owner=cls.user, type=Type.objects.get(owner=cls.user, category="expense"),
            amount=Decimal("999.00"), date=date(2026, 12, 1),
        )

    def setUp(self):
        cache.clear()

    def test_build_summary(self):
        summary = build_summary(self.user, 2026, 11)

        self.assertEqual(summary.count, 3)
        self.assertEqual(summary.totals.income, Decimal("1000.00"))
        self.assertEqual(summary.totals.expenses, Decimal("250.00"))
        self.assertEqual(summary.totals.net, Decimal("650.00"))
        self.assertEqual(summary.month_url, "https://budgie.test/transactions/2026/11/")
        self.assertEqual(summary.profile_url, "https://budgie.test/accounts/profile/")

    def test_email_content_and_totals(self):
        self.assertTrue(send_monthly_summary(self.user.pk, 2026, 11))

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        assert isinstance(message, EmailMultiAlternatives)
        self.assertEqual(message.to, ["summary@example.com"])
        self.assertEqual(message.subject, "Your Budgie summary for November 2026")
        for text in ("Hi Alex", "Transactions: 3", "Income: 1,000.00 €", "Expenses: 250.00 €",
                     "Net: 650.00 €", "Savings rate: 10.0%",
                     "https://budgie.test/transactions/2026/11/",
                     "https://budgie.test/accounts/profile/"):
            self.assertIn(text, message.body)
        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        assert isinstance(html, str)
        self.assertIn("1,000.00 €", html)
        self.assertIn('href="https://budgie.test/accounts/profile/"', html)

    def test_a_repeated_run_sends_nothing(self):
        self.assertTrue(send_monthly_summary(self.user.pk, 2026, 11))
        self.assertFalse(send_monthly_summary(self.user.pk, 2026, 11))

        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(cache.get(f"summary:{self.user.pk}:2026-11"))

    def test_empty_months_and_opted_out_users_are_skipped(self):
        self.assertFalse(send_monthly_summary(self.user.pk, 2026, 10))

        Profile.objects.filter(user=self.user).update(monthly_summary=False)
        self.assertFalse(send_monthly_summary(self.user.pk, 2026, 11))

        self.assertEqual(mail.outbox, [])

    def test_a_send_failure_removes_the_key_so_a_retry_can_send(self):
        with patch(
            "django.core.mail.EmailMultiAlternatives.send", side_effect=SMTPException("down")
        ):
            # autoretry_for turns the SMTP error into a retry.
            with self.assertRaises(Retry):
                send_monthly_summary.apply(  # pyright: ignore[reportCallIssue]
                    args=[self.user.pk, 2026, 11], throw=True
                )

        self.assertIsNone(cache.get(f"summary:{self.user.pk}:2026-11"))
        self.assertTrue(send_monthly_summary(self.user.pk, 2026, 11))
        self.assertEqual(len(mail.outbox), 1)


class SendMonthlySummariesTests(TestCase):
    def test_recipients_are_selected_by_permission_and_preference(self):
        member = User.objects.create_user("member@example.com")
        read_only = User.objects.create_user("readonly@example.com")
        read_only.groups.set([Group.objects.get(name=Role.READ_ONLY_MEMBERS)])
        opted_out = User.objects.create_user("optout@example.com")
        Profile.objects.filter(user=opted_out).update(monthly_summary=False)
        User.objects.create_user("inactive@example.com", is_active=False)
        support = User.objects.create_user("support@example.com", is_staff=True)
        support.groups.set([Group.objects.get(name=Role.SUPPORT)])

        with patch.object(send_monthly_summary, "delay") as delay:
            count = send_monthly_summaries(2026, 11)

        self.assertEqual(count, 2)
        self.assertCountEqual(
            [call.args for call in delay.call_args_list],
            [(member.pk, 2026, 11), (read_only.pk, 2026, 11)],
        )

    @patch("apps.reports.tasks.timezone.localdate", return_value=date(2026, 1, 1))
    def test_defaults_to_the_previous_month(self, localdate):
        User.objects.create_user("member@example.com")

        with patch.object(send_monthly_summary, "delay") as delay:
            send_monthly_summaries()

        self.assertEqual(delay.call_args.args[1:], (2025, 12))


class SendMonthlySummariesCommandTests(SimpleTestCase):
    def test_queues_the_given_month(self):
        output = StringIO()
        with patch.object(send_monthly_summaries, "delay") as delay:
            call_command("send_monthly_summaries", year=2026, month=11, stdout=output)

        delay.assert_called_once_with(2026, 11)
        self.assertIn("Queued monthly summaries for 2026-11.", output.getvalue())

    def test_year_and_month_go_together(self):
        with self.assertRaisesMessage(CommandError, "both --year and --month"):
            call_command("send_monthly_summaries", year=2026)


class BeatScheduleTests(SimpleTestCase):
    def test_schedule(self):
        schedule = {
            entry["task"]: entry["schedule"] for entry in settings.CELERY_BEAT_SCHEDULE.values()
        }
        self.assertEqual(schedule, {
            "apps.common.tasks.clear_expired_sessions": crontab(hour=3, minute=30),
            "apps.reports.tasks.delete_expired_exports": crontab(hour=3, minute=40),
            "apps.accounts.tasks.delete_orphaned_avatars": crontab(hour=3, minute=50),
            "apps.reports.tasks.send_monthly_summaries": crontab(hour=7, minute=0, day_of_month=1),
        })
