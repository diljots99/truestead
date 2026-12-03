"""Charge types of card lines: by rule, or by the owner (R8). Append-only: the newest row wins."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application.dto import ChargeTypeSuggestion
from pfm.cards.domain import charge_rules
from pfm.cards.infrastructure.models import CardLineClassification, CardProfile
from pfm.common.problems import Problem
from pfm.ledger.application import accounts_port

FEE_TYPES = (
    "annual_joining_fee",
    "late_fee",
    "over_limit_fee",
    "emi_processing_foreclosure_fee",
    "cash_advance_fee",
    "forex_markup",
    "fuel_surcharge",
    "other_fee",
)
INTEREST_TYPES = ("interest_revolving",)


def current(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, CardLineClassification]:
    """The newest classification of each entry."""
    result: dict[uuid.UUID, CardLineClassification] = {}
    for row in CardLineClassification.objects.filter(entry_id__in=list(entry_ids)).order_by(
        "created_at", "id"
    ):
        result[row.entry_id] = row
    return result


def suggest(lines: Iterable[accounts_port.PostedLine]) -> list[ChargeTypeSuggestion]:
    out: list[ChargeTypeSuggestion] = []
    for line in lines:
        found = charge_rules.classify(f"{line.description} {line.memo}".strip())
        out.append(
            ChargeTypeSuggestion(line.entry_id, found.charge_type, found.rule_id, found.confidence)
            if found
            else ChargeTypeSuggestion(line.entry_id, None)
        )
    return out


def classify_posted(
    audit: AuditActor, profile: CardProfile, lines: Iterable[accounts_port.PostedLine]
) -> dict[uuid.UUID, str]:
    """Store a rule-made classification for each line a rule matches. Returns entry -> type."""
    made: dict[uuid.UUID, str] = {}
    for suggestion in suggest(lines):
        if suggestion.charge_type is None or suggestion.entry_id in made:
            continue
        CardLineClassification.objects.create(
            entry_id=suggestion.entry_id,
            profile=profile,
            charge_type=suggestion.charge_type,
            rule_id=suggestion.rule_id,
            confidence=suggestion.confidence,
            created_by=audit.actor_id,
        )
        made[suggestion.entry_id] = suggestion.charge_type
    return made


def set_type(
    audit: AuditActor, profile: CardProfile, entry_id: uuid.UUID, charge_type: str
) -> CardLineClassification:
    """The owner's override (audited)."""
    if charge_type not in charge_rules.CHARGE_TYPES:
        raise Problem("That isn't a charge type we know.")
    before = current([entry_id]).get(entry_id)
    row: CardLineClassification = CardLineClassification.objects.create(
        entry_id=entry_id,
        profile=profile,
        charge_type=charge_type,
        rule_id=None,
        confidence=CardLineClassification.Confidence.OWNER,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "line_type_override",
        "card_line_classification",
        row.id,
        before={"charge_type": before.charge_type} if before else None,
        after={"charge_type": charge_type, "entry_id": str(entry_id)},
    )
    return row
