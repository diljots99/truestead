"""A bill entered by the owner when no document exists (FR-004, US1.4). No lines are posted."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import events as card_events
from pfm.cards.application import profiles
from pfm.cards.infrastructure.models import CardStatement
from pfm.common import events
from pfm.common.ids import uuid7
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor, current_tenant


@transaction.atomic
def record_manual(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    *,
    statement_date: dt.date,
    due_date: dt.date,
    total_due: Decimal,
    minimum_due: Decimal,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
) -> CardStatement:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    if due_date < statement_date:
        raise Problem("The due date can't be before the statement date.")
    if minimum_due < 0:
        raise Problem("The minimum due can't be negative.")
    new_id = uuid7()
    old = CardStatement.objects.filter(
        profile=profile, statement_date=statement_date, superseded_by__isnull=True
    ).first()
    if old is not None:
        CardStatement.objects.filter(id=old.id).update(superseded_by_id=new_id)
    row: CardStatement = CardStatement.objects.create(
        id=new_id,
        profile=profile,
        statement_date=statement_date,
        period_start=period_start,
        period_end=period_end,
        due_date=due_date,
        total_due=total_due,
        minimum_due=minimum_due,
        source=CardStatement.Source.OWNER,
        identity_result=CardStatement.Identity.NOT_CHECKED,
        fact_status=CardStatement.Fact.DERIVED,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "manual_bill",
        "card_statement",
        row.id,
        after={
            "statement_date": str(statement_date),
            "due_date": str(due_date),
            "total_due": str(total_due),
            "supersedes": str(old.id) if old else None,
        },
    )
    events.publish(
        card_events.CardBillRecorded(
            current_tenant().id, account_id, row.id, due_date, total_due, minimum_due
        )
    )
    return row
