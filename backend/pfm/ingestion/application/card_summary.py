"""The card statement hook F19 (credit cards) adopted: gate first, then record in the same
transaction as posting (`check_summary`, `record_statement`). Absent until F19 registers."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class CardSummary:
    previous_balance: Decimal
    total_amount_due: Decimal
    period_start: dt.date | None
    period_end: dt.date | None
    statement_date: dt.date | None
    purchases: Decimal
    payments: Decimal


@dataclass(frozen=True)
class SummaryCheck:
    balanced: bool
    computed_total: Decimal | None = None
    difference: Decimal | None = None


_check: Callable[[uuid.UUID, CardSummary], SummaryCheck] | None = None
_record: Callable[..., Any] | None = None


def register(
    check_summary: Callable[..., SummaryCheck], record_statement: Callable[..., Any]
) -> None:
    global _check, _record
    _check, _record = check_summary, record_statement


def check(account_id: uuid.UUID, summary: CardSummary) -> SummaryCheck | None:
    return _check(account_id, summary) if _check else None


def record(
    account_id: uuid.UUID, summary: CardSummary, document_id: uuid.UUID, entry_ids: list[uuid.UUID]
) -> Any:
    return _record(account_id, summary, document_id, entry_ids) if _record else None


def clear() -> None:
    global _check, _record
    _check = _record = None
