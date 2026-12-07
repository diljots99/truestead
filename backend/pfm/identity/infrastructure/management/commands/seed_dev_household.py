"""Create a development household with test users and two sample accounts (T036).

Test credentials are generated and written to the untracked file `.env.dev-users` at the repository
root; they are never printed or committed. Sample data only: no real financial data.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import (
    actor_for,
    add_member,
    create_household,
    run_forecast_seed_hooks,
)
from pfm.ledger.infrastructure.models import LedgerAccount, LedgerAccountParty

OWNER_EMAIL = "owner@truestead.test"
MEMBER_EMAIL = "member@truestead.test"


class Command(BaseCommand):
    help = "Create a sample household (owner + member) with HDFC Savings and ICICI Card accounts."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--with-forecast-history",
            action="store_true",
            help="Seed 12 months of synthetic history and start a first forecast run.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        users = get_user_model().objects
        if users.filter(email=OWNER_EMAIL).exists():
            raise CommandError("The development household already exists.")
        owner_pw, member_pw = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        owner = users.create_user(username=OWNER_EMAIL, email=OWNER_EMAIL, password=owner_pw)
        member = users.create_user(username=MEMBER_EMAIL, email=MEMBER_EMAIL, password=member_pw)
        for user in (owner, member):  # test accounts: skip the email verification step
            EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        tenant = create_household("Sample household", owner, "Sample owner")
        with tenant_context(tenant.id):
            membership = add_member(member, "Sample member")
            hdfc = LedgerAccount.objects.create(code="HDFC-SAV", name="HDFC Savings", type="asset")
            LedgerAccount.objects.create(code="ICICI-CARD", name="ICICI Card", type="liability")
            LedgerAccountParty.objects.create(
                ledger_account=hdfc, person_id=membership.person_id, relation="holder"
            )
            if options.get("with_forecast_history"):
                run_forecast_seed_hooks(actor_for(owner.pk))
        out = Path(settings.BASE_DIR).parent / ".env.dev-users"
        out.write_text(
            f"OWNER_EMAIL={OWNER_EMAIL}\nOWNER_PASSWORD={owner_pw}\n"
            f"MEMBER_EMAIL={MEMBER_EMAIL}\nMEMBER_PASSWORD={member_pw}\n",
            encoding="utf-8",
        )
        self.stdout.write(
            self.style.SUCCESS(f"Household created. Test credentials written to {out.name}.")
        )
