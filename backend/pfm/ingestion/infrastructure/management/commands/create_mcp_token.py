"""Create an access token for your own MCP client (full platform access, as the owner).

The token is written to the untracked file `.env.local-token` at the repository root; it is never
printed or committed. It is read-only unless you pass --write. Revoke it any time in Settings, or
let it expire. See docs/mcp.md.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import actor_for, user_tenant_id
from pfm.ingestion.application import assistant


class Command(BaseCommand):
    help = "Create a read-only (or --write) access token for your MCP client. Written to a file."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--email", required=True, help="The household owner's email.")
        parser.add_argument("--name", default="My MCP client", help="A label for the token.")
        parser.add_argument("--days", type=int, default=30, help="Valid for 1 to 90 days.")
        parser.add_argument(
            "--write",
            action="store_true",
            help="Also allow changes (record, edit, delete). Without it the token can only read.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"]).strip().lower()
        user = get_user_model().objects.filter(email=email).first()
        tenant_id = user_tenant_id(user.pk) if user else None
        if user is None or tenant_id is None:
            raise CommandError(f"No household owner has the email {email}.")
        scopes = [assistant.PLATFORM_READ]
        if options["write"]:
            scopes.append(assistant.PLATFORM_WRITE)
        with tenant_context(tenant_id):
            actor = actor_for(user.pk)
            audit = AuditActor("user", str(user.pk), "api", "")
            try:
                grant, token = assistant.create_grant(
                    actor,
                    audit,
                    client_name=str(options["name"]),
                    scopes=scopes,
                    days=int(options["days"]),
                )
            except Problem as problem:
                raise CommandError(str(problem.detail)) from problem
        out = Path(settings.BASE_DIR).parent / ".env.local-token"
        out.write_text(
            f"TRUESTEAD_API_URL=http://localhost:8000/api/v1\nTRUESTEAD_TOKEN={token}\n",
            encoding="utf-8",
        )
        kind = "read and write" if options["write"] else "read-only"
        self.stdout.write(
            self.style.SUCCESS(
                f"Created a {kind} token valid until {grant.expires_at:%d %b %Y}. "
                f"It was written to {out.name}."
            )
        )
