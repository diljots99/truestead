"""Add mutual-fund schemes to the instrument master from an AMFI NAV file saved to disk.

    manage.py load_instruments FILE [--codes 120847,135800]

A mutual-fund holding must name a scheme the platform knows. The AMFI daily NAV file lists every
scheme with its code and name, so this reads a copy the owner downloaded (nothing is fetched here),
adds the schemes not yet known. Prices are stored only for held schemes, so load them afterwards
with `load_prices amfi FILE`. Run as the owner role, like the other reference loaders.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from pfm.investments.infrastructure.models import Instrument
from pfm.investments.infrastructure.price_sources import amfi


class Command(BaseCommand):
    help = "Add mutual-fund schemes from an AMFI NAV file."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("file")
        parser.add_argument("--codes", help="only these AMFI scheme codes, comma separated")

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["file"])
        if not path.is_file():
            raise CommandError(f"No such file: {path}")
        navs = list(amfi.parse(path.read_text("utf-8", errors="replace")))
        if options.get("codes"):
            wanted = {c.strip() for c in options["codes"].split(",") if c.strip()}
            navs = [n for n in navs if n.scheme_code in wanted]
        if not navs:
            raise CommandError("No schemes were found in that file.")
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
        try:
            known = set(
                Instrument.objects.filter(identifier_type="amfi_code").values_list(
                    "identifier", flat=True
                )
            )
            fresh = [
                Instrument(
                    kind="mf_scheme",
                    identifier_type="amfi_code",
                    identifier=n.scheme_code,
                    name=n.name,
                )
                for n in navs
                if n.scheme_code not in known
            ]
            Instrument.objects.bulk_create(fresh, batch_size=2000)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
        self.stdout.write(self.style.SUCCESS(f"{len(fresh)} schemes added."))
