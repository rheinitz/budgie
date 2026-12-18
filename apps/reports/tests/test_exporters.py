import csv
from datetime import date
from decimal import Decimal
from io import StringIO

from django.test import SimpleTestCase, TestCase

from apps.accounts.models import User
from apps.categories.models import Type
from apps.reports.exporters import HEADER, safe_cell, write_transactions_csv
from apps.tags.models import Tag
from apps.transactions.models import Transaction


class SafeCellTests(SimpleTestCase):
    def test_formula_prefixes_are_escaped(self):
        for value in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"):
            with self.subTest(value=value):
                self.assertEqual(safe_cell(value), f"'{value}")

    def test_other_text_is_unchanged(self):
        for value in ("Market", "1+1", "", "a=b"):
            with self.subTest(value=value):
                self.assertEqual(safe_cell(value), value)


class WriteTransactionsCsvTests(TestCase):
    def test_writes_header_rows_and_returns_the_count(self):
        user = User.objects.create_user("csv@example.com")
        kind = Type.objects.get(owner=user, category="expense")
        tags = list(Tag.objects.filter(owner=user))
        transaction = Transaction.objects.create(
            owner=user, type=kind, amount=Decimal("12.5"), description="=HYPERLINK()",
            date=date(2026, 11, 3),
        )
        transaction.tags.set(tags)
        stream = StringIO()

        queryset = Transaction.objects.filter(owner=user)
        count = write_transactions_csv(queryset, stream)  # pyright: ignore[reportArgumentType]

        rows = list(csv.reader(StringIO(stream.getvalue())))
        self.assertEqual(count, 1)
        self.assertEqual(rows[0], HEADER)
        self.assertEqual(
            rows[1],
            [
                "2026-11-03", "Expense", kind.name, "12.50", "'=HYPERLINK()",
                ", ".join(tag.name for tag in sorted(tags, key=lambda tag: tag.name)),
            ],
        )
