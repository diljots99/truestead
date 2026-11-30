"""Grant the application role its privileges (run after every migrate, as the owner role)."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import connection

from pfm.common.db import grant_app_privileges_sql


class Command(BaseCommand):
    help = "Grant the application database role its privileges; revoke forbidden ones."

    def handle(self, *args: Any, **options: Any) -> None:
        with connection.cursor() as cursor:
            cursor.execute(grant_app_privileges_sql())
        self.stdout.write(self.style.SUCCESS("Application role privileges applied."))
