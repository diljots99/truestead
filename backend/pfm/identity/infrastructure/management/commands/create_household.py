"""Create an empty household and its owner, for using the app with your own data (local use).

Unlike `seed_dev_household` there is no sample data, no second user and no fixed email. The
generated password goes to the untracked file `.env.local-users` at the repository root; it is never
printed or committed. Point `DATABASE_URL` at your own database first (see
docs/local-development.md).
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pfm.identity.application.membership import create_household


class Command(BaseCommand):
    help = "Create an empty household with one owner. The password is written to .env.local-users."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--email", required=True, help="The owner's sign-in email.")
        parser.add_argument("--household", default="My household", help="The household's name.")
        parser.add_argument("--name", default="Me", help="The owner's display name.")
        parser.add_argument(
            "--admin",
            action="store_true",
            help="Also let this user sign in to the Django admin (development only).",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"]).strip().lower()
        if not email or "@" not in email:
            raise CommandError("Give a real email address with --email.")
        users = get_user_model().objects
        if users.filter(email=email).exists():
            raise CommandError(f"A user with the email {email} already exists.")
        password = secrets.token_urlsafe(16)
        owner = users.create_user(username=email, email=email, password=password)
        if options["admin"]:
            owner.is_staff = True
            owner.is_superuser = True
            owner.save(update_fields=["is_staff", "is_superuser"])
        EmailAddress.objects.create(user=owner, email=email, verified=True, primary=True)
        create_household(str(options["household"]), owner, str(options["name"]))
        # A container's code folders are read-only to the app, so it is told where to write.
        out = Path(
            os.environ.get("OWNER_PASSWORD_FILE")
            or Path(settings.BASE_DIR).parent / ".env.local-users"
        )
        out.write_text(f"OWNER_EMAIL={email}\nOWNER_PASSWORD={password}\n", encoding="utf-8")
        self.stdout.write(
            self.style.SUCCESS(f"Household created. The password was written to {out.name}.")
        )
