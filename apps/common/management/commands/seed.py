import os
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.common.models import SeedFile

SEED_LOCK = (1112884295, 1)


class Command(BaseCommand):
    help = "Apply each SQL seed file once."

    def handle(self, *args: Any, **options: Any) -> None:
        for seed_file in self.get_seed_files():
            self.apply_seed_file(seed_file)

    @staticmethod
    def get_seed_files() -> list[Path]:
        seed_dir = os.environ.get("SEED_DIR")
        if not seed_dir:
            raise CommandError("SEED_DIR must be set.")

        directory = Path(seed_dir)
        if not directory.is_dir():
            raise CommandError(f"Seed directory does not exist: {directory}")

        seed_files = sorted(directory.glob("*.sql"))
        if not seed_files:
            raise CommandError(f"No SQL seed files found in {directory}.")

        return seed_files

    def apply_seed_file(self, seed_file: Path) -> None:
        with transaction.atomic(), connection.cursor() as cursor:
            # Only one seed runner can check and apply files at a time.
            cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", SEED_LOCK)

            if SeedFile.objects.filter(name=seed_file.name).exists():
                self.stdout.write(f"Already applied: {seed_file.name}")
                return

            try:
                sql = seed_file.read_text(encoding="utf-8")
            except OSError as exc:
                raise CommandError(f"Cannot read {seed_file}: {exc}") from exc

            cursor.execute(sql)
            SeedFile.objects.create(name=seed_file.name)

        self.stdout.write(f"Applied: {seed_file.name}")
