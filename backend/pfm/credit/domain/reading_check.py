"""The reading check (research R5): counts and totals against the report's own summary.

Run before anything is recorded. A failure sends the report to the review queue and records
nothing. Totals are compared as exact decimals.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.credit.domain import reference
from pfm.credit.domain.schema import ReadAccount, ReadResult


@dataclass(frozen=True)
class Comparison:
    name: str
    expected: str
    found: str
    ok: bool
    location: str | None = None


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    comparisons: tuple[Comparison, ...]

    def as_json(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "comparisons": [
                {
                    "name": c.name,
                    "expected": c.expected,
                    "found": c.found,
                    "ok": c.ok,
                    "location": c.location,
                }
                for c in self.comparisons
            ],
        }


def is_closed(account: ReadAccount) -> bool:
    status = (account.bureau_status or "").strip().lower()
    mapped = reference.status_map().get(status)
    return account.close_date is not None or (mapped is not None and mapped["class"] == "closed")


def _count(name: str, expected: int | None, found: int, where: str) -> Comparison | None:
    if expected is None:
        return None
    return Comparison(name, str(expected), str(found), expected == found, where)


def _total(name: str, expected: Decimal | None, found: Decimal, where: str) -> Comparison | None:
    if expected is None:
        return None
    return Comparison(name, f"{expected:f}", f"{found:f}", expected == found, where)


def _structure(result: ReadResult) -> list[Comparison]:
    out: list[Comparison] = []
    for i, acct in enumerate(result.accounts, 1):
        if not acct.lender_name.strip() or not acct.bureau_account_type.strip():
            out.append(
                Comparison(
                    "account_has_lender_and_type", "present", "missing", False, f"account {i}"
                )
            )
        months = [m.month for m in acct.months]
        if len(set(months)) != len(months):
            out.append(
                Comparison(
                    "payment_months_unique",
                    "each month once",
                    "repeated month",
                    False,
                    f"account {i}",
                )
            )
        if result.report_date is not None and any(m > result.report_date for m in months):
            out.append(
                Comparison(
                    "payment_months_not_future",
                    "on or before the report date",
                    "later month",
                    False,
                    f"account {i}",
                )
            )
    if result.report_date is None:
        out.append(Comparison("report_date", "a report date", "none", False, "header"))
    if result.score_status == "scored":
        lo, hi = result.score_min, result.score_max
        if lo is None or hi is None:
            lo, hi = reference.scale_for(result.bureau)
        ok = result.score is not None and lo <= result.score <= hi
        out.append(
            Comparison("score_in_scale", f"{lo} to {hi}", str(result.score), ok, "score block")
        )
    elif result.score is not None:
        out.append(
            Comparison("no_score_has_no_value", "no value", str(result.score), False, "score block")
        )
    return out


def reading_check(result: ReadResult) -> CheckResult:
    s = result.summary
    accounts = result.accounts
    closed = sum(1 for a in accounts if is_closed(a))
    sanctioned = sum((a.sanctioned_amount or Decimal(0) for a in accounts), Decimal(0))
    balance = sum((a.current_balance or Decimal(0) for a in accounts), Decimal(0))
    overdue = sum((a.overdue_amount or Decimal(0) for a in accounts), Decimal(0))
    candidates = [
        _count("account_count", s.account_count, len(accounts), "summary block"),
        _count(
            "active_account_count", s.active_account_count, len(accounts) - closed, "summary block"
        ),
        _count("closed_account_count", s.closed_account_count, closed, "summary block"),
        _count("enquiry_count", s.enquiry_count, len(result.enquiries), "summary block"),
        _total("total_sanctioned", s.total_sanctioned, sanctioned, "summary block"),
        _total("total_balance", s.total_balance, balance, "summary block"),
        _total("total_overdue", s.total_overdue, overdue, "summary block"),
    ]
    comparisons = tuple([c for c in candidates if c is not None] + _structure(result))
    return CheckResult(all(c.ok for c in comparisons), comparisons)
