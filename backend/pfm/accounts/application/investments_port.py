"""F02's read functions for the investments module (F06 contracts/ingestion-port.md section 2).

`deposit_valuations` gives FD and RD value for the portfolio (FR-028); `match_candidates` exposes
the transfer-matching rules for an investment cash leg that has no bank-side counterpart yet.
Neither changes anything.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import candidates
from pfm.accounts.application.holdings import today as current_day
from pfm.accounts.domain import matching as m
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import DepositTerms
from pfm.common.money import Money
from pfm.ledger.application import accounts_port


@dataclass(frozen=True)
class DepositValuation:
    account_id: uuid.UUID
    nickname: str
    kind: str  # fd | rd
    value: Money
    status: str  # Derived: the ledger balance of the deposit account
    source: str
    as_of: dt.date


@dataclass(frozen=True)
class BankLineCandidate:
    entry_id: uuid.UUID
    line_id: uuid.UUID
    account_id: uuid.UUID
    entry_date: dt.date
    amount: Money
    description: str
    other_line_no: int
    reasons: tuple[str, ...]
    score: int  # lower is a better match


def deposit_valuations(as_of: dt.date | None = None) -> list[DepositValuation]:
    day = as_of or current_day()
    terms = list(DepositTerms.objects.select_related("account").filter(account__state="active"))
    ledger_ids = [t.account.ledger_account_id for t in terms]
    totals = accounts_port.balances(ledger_ids, day) if ledger_ids else {}
    return [
        DepositValuation(
            account_id=t.account_id,
            nickname=t.account.nickname,
            kind=t.kind,
            value=totals[t.account.ledger_account_id],
            status="Derived",
            source="deposit account balance",
            as_of=day,
        )
        for t in terms
    ]


def match_candidates(
    *,
    amount: Money,
    on: dt.date,
    outflow: bool,
    reference: str | None = None,
    window_days: int = m.MatchSettings().window_days,
) -> list[BankLineCandidate]:
    """Unlinked bank lines that could be the other side of an investment cash leg: same currency,
    the right direction, the same amount, within the date window. Best match first."""
    out_loaded, in_loaded = candidates.load()
    pool = out_loaded if outflow else in_loaded
    ref = "".join(ch for ch in (reference or "").upper() if ch.isalnum())
    found: list[BankLineCandidate] = []
    for item in pool:
        line = item.source.line
        gap = abs((line.entry_date - on).days)
        if line.amount.currency != amount.currency or gap > window_days:
            continue
        if line.amount.amount != amount.amount:
            continue
        reasons = [m.SAME_AMOUNT]
        score = gap
        if ref and ref in item.references:
            reasons.append(m.SAME_REFERENCE)
            score -= 10
        found.append(
            BankLineCandidate(
                line.entry_id,
                line.line_id,
                item.account.id,
                line.entry_date,
                line.amount,
                line.description,
                item.source.other_line_no,
                tuple(reasons),
                score,
            )
        )
    return sorted(found, key=lambda c: (c.score, c.entry_date, str(c.entry_id)))


def account_ledger_id(account_id: uuid.UUID) -> uuid.UUID:
    return repositories.accounts().get(id=account_id).ledger_account_id


def zero() -> Decimal:
    return Decimal(0)
