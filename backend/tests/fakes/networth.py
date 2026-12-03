"""Fake contributors and sources for F07 tests (T016): no database, fully scripted."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from pfm.common.networth_contract import (
    LIABILITY_KINDS,
    ChangeRef,
    CoverageDeclaration,
    Due,
    FactStatus,
    ForecastHeadline,
    InvestmentFlow,
    Kind,
    PayrollMonth,
    ShareAmount,
    SharePct,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)

OWNER = uuid.UUID("00000000-0000-0000-0000-0000000000a1")
SPOUSE = uuid.UUID("00000000-0000-0000-0000-0000000000a2")


def item(
    kind: Kind = Kind.BANK_ACCOUNT,
    value: str | None = "100.00",
    *,
    label: str = "Item",
    shares: dict[uuid.UUID, tuple[str, str]] | None = None,
    reason: UnknownReason | None = None,
    **kw: object,
) -> ValuedItem:
    """A valued item. `shares` maps person -> (legal, responsibility) rupees."""
    amount = None if value is None else Decimal(value)
    side = Side.LIABILITY if kind in LIABILITY_KINDS else Side.ASSET
    if amount is None:
        reason = reason or UnknownReason.NO_VALUATION
    share_rows = ()
    if shares and amount is not None:
        share_rows = tuple(ShareAmount(p, Decimal(a), Decimal(b)) for p, (a, b) in shares.items())
    elif amount is not None:
        share_rows = (ShareAmount(OWNER, amount, amount),)
    id_ = uuid.uuid4()
    defaults: dict[str, object] = {
        "fact_status": FactStatus.UNKNOWN if amount is None else FactStatus.DERIVED,
        "valuation_date": dt.date(2026, 11, 30),
    }
    defaults.update(kw)
    return ValuedItem(
        item_id=id_,
        source=SourceRef("fake", kind.value, str(id_)),
        side=side,
        kind=kind,
        label=label,
        value_inr=amount,
        unknown_reason=reason,
        shares=share_rows,
        **defaults,  # type: ignore[arg-type]
    )


class FakeContributor:
    def __init__(
        self,
        items: Sequence[ValuedItem] = (),
        *,
        module: str = "fake",
        kinds: frozenset[Kind] = frozenset(),
        by_date: dict[dt.date, Sequence[ValuedItem]] | None = None,
        changes: Sequence[ChangeRef] = (),
        fail: bool = False,
    ) -> None:
        self.module = module
        self._items = list(items)
        self._by_date = by_date or {}
        self._kinds = kinds or frozenset(i.kind for i in items)
        self._changes = list(changes)
        self._fail = fail
        self.calls: list[tuple[Sequence[dt.date], uuid.UUID | None]] = []

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        if self._fail:
            raise RuntimeError("source is down")
        self.calls.append((as_of_dates, acting_person))
        return {d: list(self._by_date.get(d, self._items)) for d in as_of_dates}

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        return [c for c in self._changes if c.dated <= as_of and c.created_at > since]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, self._kinds)


class FakeShareResolver:
    def __init__(self, table: dict[uuid.UUID, dict[uuid.UUID, SharePct]]) -> None:
        self._table = table

    def shares(
        self, ledger_account_ids: Sequence[uuid.UUID], dates: Sequence[dt.date]
    ) -> dict[tuple[uuid.UUID, dt.date], dict[uuid.UUID, SharePct]]:
        return {
            (a, d): self._table[a] for a in ledger_account_ids if a in self._table for d in dates
        }


class FakeObligations:
    def __init__(self, dues: Sequence[Due]) -> None:
        self._dues = list(dues)

    def dues(self, from_date: dt.date, to_date: dt.date, scope: uuid.UUID | None) -> list[Due]:
        return [d for d in self._dues if from_date <= d.due_date <= to_date]


class FakePayroll:
    def __init__(self, rows: Sequence[PayrollMonth]) -> None:
        self._rows = list(rows)

    def contributions(self, months: Sequence[str], scope: uuid.UUID | None) -> list[PayrollMonth]:
        return [r for r in self._rows if r.month in months]


class FakeFlows:
    def __init__(self, rows: Sequence[InvestmentFlow]) -> None:
        self._rows = list(rows)

    def flows(self, months: Sequence[str], scope: uuid.UUID | None) -> list[InvestmentFlow]:
        return [r for r in self._rows if r.month in months]


class FakeForecast:
    def __init__(self, headline: ForecastHeadline | None) -> None:
        self._headline = headline

    def headline(self, as_of: dt.date, months_ahead: int) -> ForecastHeadline | None:
        return self._headline
