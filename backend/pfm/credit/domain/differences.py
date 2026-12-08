"""Factual differences between two reports of one bureau (research R10).

Deterministic, stores nothing, and its output has no field that names a cause.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class SnapAccount:
    key: str
    lender_name: str
    close_date: object | None
    current_balance: Decimal | None
    credit_limit: Decimal | None
    revolving: bool
    status_class: str
    late_months: frozenset[str]  # 'YYYY-MM' with days past due above zero
    id: str | None = None


@dataclass(frozen=True)
class Snapshot:
    score: int | None
    accounts: tuple[SnapAccount, ...]
    enquiry_keys: frozenset[str]
    enquiry_names: dict[str, str]


@dataclass(frozen=True)
class DiffItem:
    kind: str
    description: str
    account_id: str | None = None
    before: str | None = None
    after: str | None = None


def _money(v: Decimal | None) -> str | None:
    return None if v is None else f"{v:f}"


def _util(a: SnapAccount) -> Decimal | None:
    if not a.revolving or a.current_balance is None or not a.credit_limit:
        return None
    return a.current_balance / a.credit_limit


def diff_reports(older: Snapshot, newer: Snapshot) -> list[DiffItem]:
    items: list[DiffItem] = []
    old = {a.key: a for a in older.accounts}
    new = {a.key: a for a in newer.accounts}
    if older.score != newer.score:
        items.append(
            DiffItem(
                "score_changed",
                "The score on the report changed.",
                before=None if older.score is None else str(older.score),
                after=None if newer.score is None else str(newer.score),
            )
        )
    for key in sorted(new.keys() - old.keys()):
        a = new[key]
        items.append(DiffItem("account_opened", f"{a.lender_name} appears on the report.", a.id))
    for key in sorted(old.keys() - new.keys()):
        a = old[key]
        items.append(
            DiffItem("account_closed", f"{a.lender_name} no longer appears on the report.", a.id)
        )
    for key in sorted(old.keys() & new.keys()):
        o, n = old[key], new[key]
        if o.current_balance != n.current_balance:
            items.append(
                DiffItem(
                    "balance_changed",
                    f"{n.lender_name}: the reported balance changed.",
                    n.id,
                    _money(o.current_balance),
                    _money(n.current_balance),
                )
            )
        if o.credit_limit != n.credit_limit:
            items.append(
                DiffItem(
                    "limit_changed",
                    f"{n.lender_name}: the reported limit changed.",
                    n.id,
                    _money(o.credit_limit),
                    _money(n.credit_limit),
                )
            )
        ou, nu = _util(o), _util(n)
        if ou != nu:
            items.append(
                DiffItem(
                    "utilisation_changed",
                    f"{n.lender_name}: utilisation changed.",
                    n.id,
                    None if ou is None else f"{ou:.4f}",
                    None if nu is None else f"{nu:.4f}",
                )
            )
        fresh = sorted(n.late_months - o.late_months)
        if fresh:
            items.append(
                DiffItem(
                    "new_late_payment",
                    f"{n.lender_name}: late payment shown for {', '.join(fresh)}.",
                    n.id,
                    None,
                    ", ".join(fresh),
                )
            )
        if n.status_class == "adverse" and o.status_class != "adverse":
            items.append(
                DiffItem(
                    "new_adverse_status",
                    f"{n.lender_name}: an adverse status is now shown.",
                    n.id,
                    o.status_class,
                    n.status_class,
                )
            )
    names = {**older.enquiry_names, **newer.enquiry_names}
    for key in sorted(newer.enquiry_keys - older.enquiry_keys):
        items.append(DiffItem("enquiry_added", f"New enquiry by {names.get(key, 'a lender')}."))
    for key in sorted(older.enquiry_keys - newer.enquiry_keys):
        items.append(
            DiffItem("enquiry_dropped", f"Enquiry by {names.get(key, 'a lender')} no longer shown.")
        )
    return items
