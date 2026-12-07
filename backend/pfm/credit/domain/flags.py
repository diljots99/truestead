"""Flag derivation (research R9): a deterministic pure function, one small rule per kind.

`derive_flags` returns the flags a report should have right now. The application layer upserts
them: a flag keeps the owner's state while its condition holds and is cleared, never deleted, when
it no longer does. Unknown platform facts are never read as zero (Principle I).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

SEVERITY = {
    "unknown_account": "attention",
    "possible_match_unconfirmed": "review",
    "late_payment": "attention",
    "adverse_status": "attention",
    "overdue_amount": "attention",
    "balance_difference": "review",
    "closed_reported_open": "review",
    "guarantor_or_joint": "info",
    "unrecognised_enquiry": "attention",
    "missing_from_report": "review",
    "identity_mismatch": "attention",
}
KINDS = tuple(SEVERITY)


@dataclass(frozen=True)
class PlatformView:
    """What the platform knows about the record an account is linked to."""

    record: dict[str, str]
    outstanding: Decimal | None  # as of the report date; None = unknown
    closed: bool = False
    close_date: dt.date | None = None
    month_status: dict[str, str] = field(default_factory=dict)  # 'YYYY-MM' -> on_time | late


@dataclass(frozen=True)
class MonthView:
    month: dt.date
    days_past_due: int | None
    status_code: str | None
    cls: str  # on_time, late, adverse, no_data


@dataclass(frozen=True)
class AccountView:
    key: str  # stable within the report: the tradeline key (hex)
    lender_name: str
    ownership: str
    match_state: str
    status_class: str
    adverse_label: str | None
    bureau_status: str | None
    close_date: dt.date | None
    date_reported: dt.date | None
    current_balance: Decimal | None
    overdue_amount: Decimal | None
    months: tuple[MonthView, ...] = ()
    platform: PlatformView | None = None
    account_type: str = ""
    open_date: dt.date | None = None
    coverage_gap: bool = False  # no platform module answers for this kind: never claim "unknown"


@dataclass(frozen=True)
class EnquiryView:
    key: str
    lender_name: str
    enquiry_date: dt.date
    recognised: str  # unmarked, recognised, not_recognised
    purpose: str | None = None


@dataclass(frozen=True)
class MissingView:
    record: dict[str, str]
    display_name: str


@dataclass(frozen=True)
class FlagSettings:
    balance_difference_tolerance: Decimal = Decimal("1.00")
    closed_open_delay_days: int = 45
    rule_switches: dict[str, bool] = field(default_factory=dict)

    def enabled(self, kind: str) -> bool:
        return self.rule_switches.get(kind, True)


@dataclass(frozen=True)
class ReportView:
    report_date: dt.date
    identity_check: str | None
    accounts: tuple[AccountView, ...]
    enquiries: tuple[EnquiryView, ...] = ()
    missing: tuple[MissingView, ...] = ()


@dataclass(frozen=True)
class FlagSpec:
    kind: str
    subject_key: str
    details: dict[str, Any]
    account_key: str | None = None
    enquiry_key: str | None = None
    record: dict[str, str] | None = None

    @property
    def severity(self) -> str:
        return SEVERITY[self.kind]


def month_label(month: dt.date) -> str:
    return f"{month.year:04d}-{month.month:02d}"


def platform_agreement(report_class: str, platform_status: str | None) -> str:
    """agrees, disagrees or unknown for a late or adverse report month."""
    if platform_status is None:
        return "unknown"
    return "agrees" if platform_status == "late" else "disagrees"


def _matching(a: AccountView) -> list[FlagSpec]:
    if a.coverage_gap:
        return []
    if a.match_state == "unknown":
        return [
            FlagSpec(
                "unknown_account",
                a.key,
                {
                    "lender": a.lender_name,
                    "account_type": a.account_type,
                    "open_date": a.open_date.isoformat() if a.open_date else None,
                },
                account_key=a.key,
            )
        ]
    if a.match_state == "possible_match":
        return [
            FlagSpec(
                "possible_match_unconfirmed", a.key, {"lender": a.lender_name}, account_key=a.key
            )
        ]
    return []


def _late(a: AccountView) -> list[FlagSpec]:
    out = []
    for m in a.months:
        if m.cls not in ("late", "adverse") or not (m.days_past_due or 0) > 0:
            continue
        label = month_label(m.month)
        status = a.platform.month_status.get(label) if a.platform else None
        out.append(
            FlagSpec(
                "late_payment",
                f"{a.key}:{label}",
                {
                    "lender": a.lender_name,
                    "month": label,
                    "days_past_due": m.days_past_due,
                    "platform": platform_agreement(m.cls, status) if a.platform else "unknown",
                },
                account_key=a.key,
                record=a.platform.record if a.platform else None,
            )
        )
    return out


def _adverse(a: AccountView) -> list[FlagSpec]:
    if a.status_class != "adverse":
        return []
    return [
        FlagSpec(
            "adverse_status",
            a.key,
            {"lender": a.lender_name, "status": a.bureau_status, "label": a.adverse_label},
            account_key=a.key,
        )
    ]


def _overdue(a: AccountView) -> list[FlagSpec]:
    if a.overdue_amount is None or a.overdue_amount <= 0:
        return []
    return [
        FlagSpec(
            "overdue_amount",
            a.key,
            {"lender": a.lender_name, "overdue": f"{a.overdue_amount:f}"},
            account_key=a.key,
        )
    ]


def _balance(a: AccountView, s: FlagSettings, report_date: dt.date) -> list[FlagSpec]:
    p = a.platform
    if (
        a.match_state != "matched"
        or p is None
        or p.outstanding is None
        or a.current_balance is None
    ):
        return []
    diff = a.current_balance - p.outstanding
    if abs(diff) <= s.balance_difference_tolerance:
        return []
    delayed = a.date_reported is not None and a.date_reported < report_date
    return [
        FlagSpec(
            "balance_difference",
            a.key,
            {
                "lender": a.lender_name,
                "report_balance": f"{a.current_balance:f}",
                "platform_balance": f"{p.outstanding:f}",
                "difference": f"{diff:f}",
                "reporting_delay_note": delayed,
                "as_of": report_date.isoformat(),
            },
            account_key=a.key,
            record=p.record,
        )
    ]


def _closed_open(a: AccountView, s: FlagSettings, report_date: dt.date) -> list[FlagSpec]:
    p = a.platform
    if a.match_state != "matched" or p is None or not p.closed or p.close_date is None:
        return []
    if a.close_date is not None or a.status_class == "closed":
        return []
    if (report_date - p.close_date).days <= s.closed_open_delay_days:
        return []
    return [
        FlagSpec(
            "closed_reported_open",
            a.key,
            {"lender": a.lender_name, "platform_close_date": p.close_date.isoformat()},
            account_key=a.key,
            record=p.record,
        )
    ]


def _guarantor(a: AccountView) -> list[FlagSpec]:
    if a.ownership in ("individual", "unknown"):
        return []
    return [
        FlagSpec(
            "guarantor_or_joint",
            a.key,
            {
                "lender": a.lender_name,
                "ownership": a.ownership,
                "note": "A guarantee is not your debt unless it is called.",
            },
            account_key=a.key,
        )
    ]


def derive_flags(report: ReportView, settings: FlagSettings | None = None) -> list[FlagSpec]:
    s = settings or FlagSettings()
    specs: list[FlagSpec] = []
    for a in report.accounts:
        specs += _matching(a)
        specs += _late(a)
        specs += _adverse(a)
        specs += _overdue(a)
        specs += _balance(a, s, report.report_date)
        specs += _closed_open(a, s, report.report_date)
        specs += _guarantor(a)
    for e in report.enquiries:
        if e.recognised == "not_recognised":
            specs.append(
                FlagSpec(
                    "unrecognised_enquiry",
                    e.key,
                    {
                        "lender": e.lender_name,
                        "enquiry_date": e.enquiry_date.isoformat(),
                        "purpose": e.purpose,
                    },
                    enquiry_key=e.key,
                )
            )
    for m in report.missing:
        specs.append(
            FlagSpec(
                "missing_from_report",
                f"{m.record['kind']}:{m.record['id']}",
                {"display_name": m.display_name},
                record=m.record,
            )
        )
    if report.identity_check == "mismatch":
        specs.append(FlagSpec("identity_mismatch", "report", {}))
    return [sp for sp in specs if s.enabled(sp.kind)]
