"""Load prices from a published file (a stored sample, or a download saved to disk).

    manage.py load_prices amfi FILE
    manage.py load_prices exchange NSE_FILE [--bse BSE_FILE]
    manage.py load_prices nps|bullion|crypto|foreign FILE

Live fetching uses `price_sources.fetch.get` with the configured, allow-listed hosts; this command
reads local files so a recorded response can be replayed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from pfm.common.clock import get_clock
from pfm.investments.application import price_load
from pfm.investments.infrastructure.price_sources import bullion, exchange, json_prices, nps

SOURCES = ("amfi", "exchange", "nps", "bullion", "crypto", "foreign")


class Command(BaseCommand):
    help = "Load prices from a published file."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("source", choices=SOURCES)
        parser.add_argument("file")
        parser.add_argument("--bse", help="BSE file used where NSE has no price")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"])
        if not path.is_file():
            raise CommandError(f"No such file: {path}")
        text = path.read_text("utf-8")
        source = options["source"]
        now = get_clock().now()
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
        try:
            if source == "bullion":
                count = price_load.load_bullion(bullion.parse(text), now)
            else:
                if source == "amfi":
                    quotes = price_load.quotes_from_amfi(text)
                elif source == "exchange":
                    bse = Path(options["bse"]).read_text("utf-8") if options.get("bse") else ""
                    quotes = exchange.with_fallback(text, bse)
                elif source == "nps":
                    quotes = list(nps.parse(text))
                elif source == "crypto":
                    quotes = list(json_prices.parse_crypto(text))
                else:
                    quotes = list(json_prices.parse_foreign(text))
                count = price_load.load_quotes(quotes, now)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
        self.stdout.write(self.style.SUCCESS(f"{count} price(s) stored."))
