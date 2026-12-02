"""Restore the latest backup into a scratch database and verify every document (SC-011).

Needs the offline `age` private key (`--identity`) and DOCUMENT_MASTER_KEY in the environment.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.documents.infrastructure import backup


class Command(BaseCommand):
    help = "Restore the latest backup into a scratch database and check every document"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--identity", required=True, help="path to the age private key file")

    def handle(self, *args: Any, **options: Any) -> None:
        run = backup.restore_test(options["identity"])
        if run.status != "succeeded":
            raise CommandError(run.reason or "The restore test failed.")
        self.stdout.write(f"Restore test passed: {run.documents_checked} documents verified.")
