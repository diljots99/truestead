"""The report schema a reader must produce (data-model.md, research R3).

Everything here is plain immutable data. A reader, built in or made by the household, turns a bureau
report into a `ReadResult`; nothing is recorded until `reading_check` has accepted it.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

BUREAUS = ("cibil", "experian", "equifax", "crif")
OWNERSHIPS = ("individual", "joint", "guarantor", "authorised_user", "unknown")
DETAIL_KINDS = ("name", "pan", "dob", "address", "phone", "email", "other_id")
SCORE_STATUSES = ("scored", "no_score_insufficient_history", "not_read")


@dataclass(frozen=True)
class ReadMonth:
    month: dt.date  # first day of the month
    days_past_due: int | None = None  # None = not reported; 0 = on time
    status_code: str | None = None


@dataclass(frozen=True)
class ReadAccount:
    lender_name: str
    bureau_account_type: str
    ownership: str = "individual"
    number_masked: str | None = None
    number_last4: str | None = None
    open_date: dt.date | None = None
    close_date: dt.date | None = None
    date_reported: dt.date | None = None
    sanctioned_amount: Decimal | None = None
    credit_limit: Decimal | None = None
    current_balance: Decimal | None = None
    overdue_amount: Decimal | None = None
    bureau_status: str | None = None
    months: tuple[ReadMonth, ...] = ()


@dataclass(frozen=True)
class ReadEnquiry:
    enquiry_date: dt.date
    lender_name: str
    purpose: str | None = None
    amount: Decimal | None = None


@dataclass(frozen=True)
class ReadDetail:
    kind: str
    value: str


@dataclass(frozen=True)
class ReadSummary:
    """The report's own summary block; every figure is optional because layouts differ."""

    account_count: int | None = None
    active_account_count: int | None = None
    closed_account_count: int | None = None
    enquiry_count: int | None = None
    total_sanctioned: Decimal | None = None
    total_balance: Decimal | None = None
    total_overdue: Decimal | None = None


@dataclass(frozen=True)
class ReadResult:
    bureau: str
    report_date: dt.date | None
    score_status: str = "scored"
    score: int | None = None
    score_min: int | None = None
    score_max: int | None = None
    score_version_label: str | None = None
    report_ref: str | None = None  # the bureau's report or control number
    details: tuple[ReadDetail, ...] = ()
    accounts: tuple[ReadAccount, ...] = ()
    enquiries: tuple[ReadEnquiry, ...] = ()
    summary: ReadSummary = field(default_factory=ReadSummary)


@dataclass(frozen=True)
class ReadFailure:
    """The reader could not read the document at all (unknown layout, no text)."""

    reason: str
