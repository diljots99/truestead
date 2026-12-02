"""Run one backup now: encrypted dump, missing objects, retention (research R17)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.documents.infrastructure import backup


class Command(BaseCommand):
    help = "Back up the database (age-encrypted) and storage objects to the second location"

    def handle(self, *args: Any, **options: Any) -> None:
        run = backup.run_backup()
        if run.status != "succeeded":
            raise CommandError(run.reason or "The backup failed.")
        self.stdout.write(f"Backed up {run.db_dump_name}; {run.objects_copied} objects copied.")
