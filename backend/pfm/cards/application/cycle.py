"""Billing cycle: owner-set or confirmed, with a labelled proposal from past statements (R11)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import fmt, profiles
from pfm.cards.application.statements import current_day, current_statements
from pfm.cards.domain import cycle as rules
from pfm.cards.infrastructure.models import CardCycleVersion, CardProfile
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor


def confirmed_versions(profile: CardProfile) -> list[CardCycleVersion]:
    """Every version that counts (a proposal never does), newest first: one query."""
    return list(
        profile.cycles.exclude(status=CardCycleVersion.Status.PROPOSED).order_by(
            "-effective_from", "-created_at"
        )
    )


def version_in_force(
    versions: list[CardCycleVersion], day: dt.date | None = None
) -> CardCycleVersion | None:
    """The first of `versions` (newest first) in force on `day`."""
    return next((v for v in versions if day is None or v.effective_from <= day), None)


def current_version(profile: CardProfile, day: dt.date | None = None) -> CardCycleVersion | None:
    """The newest version in force on `day`; a proposal never counts until confirmed."""
    return version_in_force(confirmed_versions(profile), day)


def rate_on(
    profile: CardProfile, day: dt.date, versions: list[CardCycleVersion] | None = None
) -> Decimal | None:
    version = version_in_force(confirmed_versions(profile) if versions is None else versions, day)
    return version.monthly_rate if version else None


def gst_on(
    profile: CardProfile, day: dt.date, versions: list[CardCycleVersion] | None = None
) -> Decimal | None:
    version = version_in_force(confirmed_versions(profile) if versions is None else versions, day)
    return version.gst_rate if version else None


def proposal(profile: CardProfile) -> rules.CycleProposal | None:
    pairs = [
        (s.statement_date, s.due_date)
        for s in current_statements(profile)
        if s.due_date is not None
    ][:6]
    return rules.propose(pairs)


def expected(profile: CardProfile, after: dt.date) -> dict[str, object] | None:
    version = current_version(profile)
    if version is None:
        return None
    statement, due = rules.expected_dates(version.statement_day, version.due_days, after)
    return {
        "statement_date": statement.isoformat(),
        "due_date": due.isoformat(),
        "fact_status": "derived" if version.status != "proposed" else "inferred",
        "label": "expected",
    }


@transaction.atomic
def set_cycle(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    *,
    effective_from: dt.date,
    statement_day: int,
    due_days: int,
    monthly_rate: Decimal | None = None,
    gst_rate: Decimal | None = None,
    confirm_proposal: bool = False,
) -> CardCycleVersion:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    if not 1 <= statement_day <= 31:
        raise Problem("The statement day is a day of the month, 1 to 31.")
    if not 1 <= due_days <= 60:
        raise Problem("The due period is 1 to 60 days after the statement.")
    for name, value in (("interest rate", monthly_rate), ("GST rate", gst_rate)):
        if value is not None and value < 0:
            raise Problem(f"The {name} can't be negative.")
    if profile.cycles.filter(effective_from=effective_from).exclude(status="proposed").exists():
        raise Problem("There is already a cycle from that date. Choose a later date.")
    row: CardCycleVersion = CardCycleVersion.objects.create(
        profile=profile,
        effective_from=effective_from,
        statement_day=statement_day,
        due_days=due_days,
        monthly_rate=monthly_rate,
        gst_rate=gst_rate,
        status=CardCycleVersion.Status.CONFIRMED
        if confirm_proposal
        else CardCycleVersion.Status.OWNER,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "cycle_change",
        "card_profile",
        profile.id,
        after={
            "effective_from": str(effective_from),
            "statement_day": statement_day,
            "due_days": due_days,
            "status": row.status,
        },
    )
    return row


def cycle_json(profile: CardProfile) -> dict[str, object]:
    version = current_version(profile)
    proposed = proposal(profile) if version is None else None
    return {
        "current": None
        if version is None
        else {
            "effective_from": version.effective_from.isoformat(),
            "statement_day": version.statement_day,
            "due_days": version.due_days,
            "monthly_rate": fmt.amount(version.monthly_rate)
            if version.monthly_rate is not None
            else None,
            "gst_rate": fmt.amount(version.gst_rate) if version.gst_rate is not None else None,
            "status": version.status,
        },
        "proposal": None
        if proposed is None
        else {
            "statement_day": proposed.statement_day,
            "due_days": proposed.due_days,
            "fact_status": "inferred",
            "needs_confirmation": True,
        },
        "next": expected(profile, current_day()),
    }
