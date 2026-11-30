"""Recompute every household's audit hash chain and report any break (research R8)."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from pfm.audit.application.services import verify_chain
from pfm.common.tenancy import tenant_context


class Command(BaseCommand):
    help = "Verify the hash chain of the audit log for every household."

    def handle(self, *args: Any, **options: Any) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM all_tenant_ids()")
            tenant_ids = [row[0] for row in cursor.fetchall()]
        broken = []
        for tenant_id in tenant_ids:
            with tenant_context(tenant_id):
                ok, count, bad = verify_chain()
            if ok:
                self.stdout.write(f"{tenant_id}: {count} records, chain intact")
            else:
                broken.append(tenant_id)
                self.stderr.write(f"{tenant_id}: chain broken at sequence {bad}")
        if broken:
            raise CommandError(f"Audit chain broken for {len(broken)} household(s)")
        self.stdout.write(self.style.SUCCESS("All audit chains intact."))
