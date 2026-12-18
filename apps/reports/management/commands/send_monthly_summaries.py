from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.reports.summaries import previous_month
from apps.reports.tasks import send_monthly_summaries


class Command(BaseCommand):
    help = "Queue the monthly summary emails. Defaults to the previous month."

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int)
        parser.add_argument("--month", type=int, choices=range(1, 13), metavar="{1-12}")

    def handle(self, *args, year=None, month=None, **options):
        if (year is None) != (month is None):
            raise CommandError("Give both --year and --month, or neither.")
        if year is None:
            year, month = previous_month(timezone.localdate())
        send_monthly_summaries.delay(year, month)
        self.stdout.write(f"Queued monthly summaries for {year}-{month:02}.")
