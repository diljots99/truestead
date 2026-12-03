"""Load working days for a year: weekdays minus the holidays in an optional file (one ISO date
per line, from the published exchange holiday list). Without a file, weekdays only."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from pfm.investments.infrastructure.models import BusinessCalendar


class Command(BaseCommand):
    help = "Load the business calendar for a year."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("year", type=int)
        parser.add_argument("--holidays", help="text file with one ISO date per line")

    def handle(self, *args: Any, **options: Any) -> None:
        year = options["year"]
        holidays: set[dt.date] = set()
        if options.get("holidays"):
            holidays = {
                dt.date.fromisoformat(line.strip())
                for line in Path(options["holidays"]).read_text("utf-8").splitlines()
                if line.strip()
            }
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
        try:
            day = dt.date(year, 1, 1)
            while day.year == year:
                BusinessCalendar.objects.update_or_create(
                    day=day,
                    defaults={
                        "is_working_day": day.weekday() < 5 and day not in holidays,
                        "source": "weekdays" if not holidays else "weekdays minus holiday file",
                    },
                )
                day += dt.timedelta(days=1)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
        self.stdout.write(self.style.SUCCESS(f"Calendar for {year} loaded."))
