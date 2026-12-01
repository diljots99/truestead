"""CoverageService: which statement months each account has, and which are missing (FR-019, R7).

Everything is computed on read from the live statements and the account's dates; nothing is
stored, so there is no second copy to drift. An account whose statements are not expected (a cash
wallet, a deposit) never shows a gap.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.accounts.application import accounts, holdings
from pfm.accounts.domain import coverage as rules
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor

PAGE_SIZE = 50


def _month_arg(raw: str | None, name: str) -> str | None:
    if not raw:
        return None
    if len(raw) != 7 or raw[4] != "-" or not raw[:4].isdigit() or not raw[5:].isdigit():
        raise Problem(f"{name} must be a month like 2026-04.")
    if not 1 <= int(raw[5:]) <= 12:
        raise Problem(f"{name} must be a month like 2026-04.")
    return raw


def _spans(account_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[rules.Span]]:
    """Live statements per account as day spans."""
    found: dict[uuid.UUID, list[rules.Span]] = {}
    rows = Statement.objects.filter(account_id__in=account_ids).exclude(state="superseded")
    for s in rows.order_by("period_start"):
        found.setdefault(s.account_id, []).append(
            rules.Span(s.period_start, s.period_end, s.state, str(s.id))
        )
    return found


def _month_json(month: rules.MonthCoverage) -> dict[str, Any]:
    return {
        "month": month.month,
        "state": month.state,
        "uncovered_ranges": [
            {"from": a.isoformat(), "to": b.isoformat()} for a, b in month.uncovered_ranges
        ],
        "statement_ids": list(month.statement_ids),
    }


def _classify(
    account: FinancialAccount,
    spans: list[rules.Span],
    first: str,
    last: str,
    today: dt.date,
) -> list[rules.MonthCoverage]:
    return rules.classify(
        first,
        last,
        opened=account.open_date,
        closed=account.close_date,
        spans=spans,
        today=today,
        expected=account.statements_expected,
    )


def for_account(
    actor: Actor, account_id: uuid.UUID, first: str | None, last: str | None
) -> dict[str, Any]:
    """Month-by-month coverage of one account. Defaults to the last twelve months."""
    account = accounts.get_account(actor, account_id)
    today = holdings.today()
    this_month = rules.month_key(today)
    start = _month_arg(first, "from") or rules.add_months(this_month, -11)
    end = _month_arg(last, "to") or this_month
    if start > end:
        raise Problem("from must not be after to.")
    if len(rules.months_between(start, end)) > 120:
        raise Problem("Ask for at most 120 months at a time.")
    spans = _spans([account.id]).get(account.id, [])
    return {
        "account_id": str(account.id),
        "statements_expected": account.statements_expected,
        "months": [_month_json(m) for m in _classify(account, spans, start, end, today)],
    }


def all_gaps(actor: Actor, cursor: str | None) -> dict[str, Any]:
    """Every missing, partial, unreconciled or broken month across the accounts the caller can
    see, oldest first, from each account's opening month to the last completed month."""
    today = holdings.today()
    last = rules.add_months(rules.month_key(today), -1)
    rows = [a for a in accounts._visible(actor, repositories.accounts()) if a.statements_expected]
    spans = _spans([a.id for a in rows])
    gaps: list[tuple[str, str, FinancialAccount, rules.MonthCoverage]] = []
    for account in rows:
        for month in _classify(
            account, spans.get(account.id, []), rules.month_key(account.open_date), last, today
        ):
            if month.state in rules.GAP_STATES:
                gaps.append((month.month, account.nickname.lower(), account, month))
    gaps.sort(key=lambda g: (g[0], g[1], str(g[2].id)))
    try:
        offset = int(cursor) if cursor else 0
    except ValueError as exc:
        raise Problem("That page marker isn't valid.") from exc
    page = gaps[offset : offset + PAGE_SIZE]
    more = offset + PAGE_SIZE < len(gaps)
    return {
        "next_cursor": str(offset + PAGE_SIZE) if more else None,
        "results": [
            {
                **_month_json(month),
                "account": {
                    "id": str(account.id),
                    "nickname": account.nickname,
                    "type": account.type,
                    "last4": account.last4,
                },
            }
            for _m, _n, account, month in page
        ],
    }
