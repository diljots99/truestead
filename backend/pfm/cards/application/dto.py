"""Frozen DTOs of the cards ports (module-ports.md). Money is `Decimal`."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class PointsLine:
    opening: int | None = None
    earned: int | None = None
    redeemed: int | None = None
    expired: int | None = None
    closing: int | None = None
    expiring_soon_points: int | None = None
    expiring_on: dt.date | None = None


@dataclass(frozen=True)
class PlanTerms:
    """What the issuer prints about an EMI: used to find or create the plan."""

    principal: Decimal
    annual_rate: Decimal | None = None
    tenure_months: int | None = None
    instalment_amount: Decimal | None = None
    processing_fee: Decimal | None = None


@dataclass(frozen=True)
class EmiInstalmentLine:
    sequence: int
    principal: Decimal
    interest: Decimal
    tax: Decimal
    issuer_remaining_principal: Decimal | None = None
    plan_id: uuid.UUID | None = None
    plan_terms: PlanTerms | None = None
    interest_entry_id: uuid.UUID | None = None
    pre_closure: bool = False


@dataclass(frozen=True)
class EmiConversionLine:
    """A purchase the issuer converted to an EMI; `credit_shown` says the statement credited it."""

    terms: PlanTerms
    credit_shown: bool
    source_entry_id: uuid.UUID | None = None


@dataclass(frozen=True)
class CardSummary:
    statement_date: dt.date
    opening: Decimal
    purchases: Decimal
    emis_billed: Decimal
    interest: Decimal
    fees: Decimal
    taxes: Decimal
    payments_credits: Decimal
    total_due: Decimal
    due_date: dt.date | None = None
    minimum_due: Decimal | None = None
    period_start: dt.date | None = None
    period_end: dt.date | None = None
    new_emi_conversions: Decimal | None = None
    points: PointsLine | None = None
    emi_instalments: tuple[EmiInstalmentLine, ...] = ()
    emi_conversions: tuple[EmiConversionLine, ...] = ()
    # False when the parser read only totals (no split into fees, taxes, interest): then only
    # purchases and payments are compared with the posted lines.
    breakdown_known: bool = True


@dataclass(frozen=True)
class DocumentRef:
    document_id: uuid.UUID
    source_ref: str | None = None


@dataclass(frozen=True)
class LineHolder:
    entry_id: uuid.UUID
    last4: str | None = None  # the add-on card's last 4 shown on the line; None = primary holder
    person_id: uuid.UUID | None = None


@dataclass(frozen=True)
class SummaryCheck:
    balanced: bool
    computed_total: Decimal | None = None
    difference: Decimal | None = None


@dataclass(frozen=True)
class MismatchFlag:
    kind: str
    summary_amount: Decimal
    lines_amount: Decimal


@dataclass(frozen=True)
class RecordedStatement:
    statement_id: uuid.UUID
    already_recorded: bool = False
    superseded_id: uuid.UUID | None = None
    mismatches: tuple[MismatchFlag, ...] = ()
    flags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ChargeTypeSuggestion:
    entry_id: uuid.UUID
    charge_type: str | None
    rule_id: str | None = None
    confidence: str | None = None
