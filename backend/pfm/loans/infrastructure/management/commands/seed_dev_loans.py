"""Add sample loans to the development household (T040). Sample data only, no real data."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pfm.accounts.application import registration
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import actor_for, user_tenant_id
from pfm.identity.infrastructure.models import Person
from pfm.ledger.application.posting import PostingContext
from pfm.loans.application import pledges, register
from pfm.loans.application.register import NewLoan, TermInput

D = Decimal
START = dt.date(2026, 4, 1)


class Command(BaseCommand):
    help = "Add a home, a personal, a gold (Mother's name), a credit line and a friend loan."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--owner-email", default="owner@truestead.test")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        user = get_user_model().objects.filter(email=options["owner_email"]).first()
        tenant_id = user_tenant_id(user.pk) if user else None
        if user is None or tenant_id is None:
            raise CommandError("Run seed_dev_household first, or pass --owner-email.")
        with tenant_context(tenant_id):
            actor = actor_for(user.pk)
            audit = AuditActor("system", "seed_dev_loans", "system", "")
            owner: list[tuple[uuid.UUID, Decimal, Decimal | None]] = [
                (actor.person_id, D(100), None)
            ]
            mother = Person.objects.create(
                display_name="Mother", kind="other", relationship="parent"
            )
            friend = Person.objects.create(
                display_name="Friend", kind="other", relationship="friend", in_household=False
            )
            bank = registration.register(
                actor,
                audit,
                registration.Registration(
                    type="savings",
                    nickname="Seed Savings",
                    currency="INR",
                    open_date=START,
                    holders=owner,
                    institution_code="HDFC",
                    last4="0001",
                    opening_balance=Money("1000000.00", "INR"),
                ),
                PostingContext(actor=audit),
            ).account
            terms = TermInput(
                START, fixed_rate=D("8.5"), emi_amount=D("32500.00"), tenure_months=240
            )
            common: dict[str, Any] = {"currency": "INR", "open_date": START, "start_date": START}
            specs = [
                {
                    "kind": "home",
                    "nickname": "Seed home loan",
                    "holders": owner,
                    "last4": "1001",
                    "lender_institution_code": "HDFC",
                    "emi_day": 5,
                    "repaying_financial_account_id": bank.id,
                    "terms": terms,
                    "opening_outstanding": D("3240000.00"),
                    "purpose": "self_occupied",
                },
                {
                    "kind": "personal",
                    "nickname": "Seed personal loan",
                    "holders": owner,
                    "last4": "1002",
                    "lender_institution_code": "HDFC",
                    "emi_day": 10,
                    "repaying_financial_account_id": bank.id,
                    "terms": TermInput(
                        START, fixed_rate=D("12"), emi_amount=D("11000.00"), tenure_months=48
                    ),
                    "opening_outstanding": D("400000.00"),
                },
                {
                    "kind": "gold",
                    "nickname": "Seed gold loan (Mother)",
                    "holders": [(mother.id, D(100), None)],
                    "last4": "1003",
                    "lender_institution_code": "HDFC",
                    "repayment_pattern": "interest_only_bullet",
                    "terms": TermInput(START, fixed_rate=D("9")),
                    "opening_outstanding": D("150000.00"),
                },
                {
                    "kind": "credit_line",
                    "nickname": "Seed credit line",
                    "holders": owner,
                    "last4": "1004",
                    "lender_institution_code": "HDFC",
                    "repayment_pattern": "drawdown",
                    "credit_limit": D("200000"),
                    "terms": TermInput(START, fixed_rate=D("14")),
                    "opening_outstanding": D("50000.00"),
                },
                {
                    "kind": "private_given",
                    "nickname": "Seed loan to a friend",
                    "holders": owner,
                    "last4": "1005",
                    "lender_person_id": friend.id,
                    "repayment_pattern": "no_fixed_schedule",
                    "opening_outstanding": D("50000.00"),
                },
            ]
            for spec in specs:
                loan, _ = register.register_loan(actor, audit, NewLoan(**{**common, **spec}))
                if loan.kind == "gold":
                    pledges.add_pledge(
                        actor,
                        audit,
                        loan,
                        description="Chain",
                        weight_grams=D("40"),
                        pledged_on=START,
                        karat=22,
                    )
        self.stdout.write(self.style.SUCCESS(f"Added {len(specs)} sample loans."))
