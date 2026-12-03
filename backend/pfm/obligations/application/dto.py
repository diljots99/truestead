"""Plain data the services accept, so the API, the assistant and the importers share one path."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

KINDS = (
    "bill",
    "emi",
    "card_bill",
    "premium",
    "tax",
    "fee",
    "maintenance",
    "subscription",
    "other",
)
SOURCES = (
    "manual",
    "ledger_recurring",
    "loan_emi",
    "card_bill",
    "subscription_proposal",
    "document_expiry",
    "bill_email",
)
PAYMENT_METHODS = ("manual", "nach", "upi_autopay", "card_si")


@dataclass
class TermsData:
    effective_from: dt.date
    schedule_kind: str
    anchor_date: dt.date
    responsible_person_id: uuid.UUID
    payment_method: str = "manual"
    amount: Decimal | None = None
    estimate: Decimal | None = None
    currency: str = "INR"
    interval_n: int | None = None
    paying_account_id: uuid.UUID | None = None
    reminder_offsets: list[int] | None = None
    amount_is_fixed: bool = False


@dataclass
class ObligationData:
    kind: str
    payee_label: str
    terms: TermsData
    payee_counterparty: str | None = None
    category_id: uuid.UUID | None = None
    linked_type: str | None = None
    linked_id: uuid.UUID | None = None
    property_label: str | None = None
    notify_owner_when_overdue: bool = True
    watched_sender: str | None = None
    consumer_number: str | None = None
    source: str = "manual"
    source_ref: uuid.UUID | None = None
    owner_module: str | None = None
    confirm_duplicate: bool = False
    extra: dict[str, object] = field(default_factory=dict)
