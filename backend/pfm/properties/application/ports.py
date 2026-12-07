"""Ports to other modules (T018). Properties calls other modules only through these.

Each port has a default that refuses with `PortUnavailable` until its adapter is wired, so a
missing integration fails loudly instead of recording something that never reached the ledger.
Tests bind fakes with `bind`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.properties.application.errors import PortUnavailable


@dataclass(frozen=True)
class LegalHolder:
    person_id: uuid.UUID
    percent: Decimal


@dataclass(frozen=True)
class AssetInfo:
    asset_id: uuid.UUID
    name: str
    legal_holders: tuple[LegalHolder, ...]


class AssetPort(Protocol):
    def get_property_asset(self, asset_id: uuid.UUID) -> AssetInfo | None: ...


@dataclass(frozen=True)
class CreditRef:
    entry_id: uuid.UUID
    line_id: uuid.UUID | None
    account_id: uuid.UUID
    amount: Decimal
    currency: str
    narration: str
    on: dt.date


@dataclass(frozen=True)
class SettlementPosting:
    tenancy_id: uuid.UUID
    property_id: uuid.UUID
    unit_id: uuid.UUID
    released: Decimal
    cost_deductions: Decimal
    arrears_deductions: Decimal
    recharge_deductions: Decimal
    refund: Decimal
    shortfall: Decimal
    refund_account_id: uuid.UUID | None
    currency: str
    on: dt.date


class LedgerPort(Protocol):
    def get_credit(self, entry_id: uuid.UUID) -> CreditRef | None:
        """A posted credit to an account, or None when it is not one."""

    def reclassify_credit(
        self,
        entry_id: uuid.UUID,
        template: str,
        property_id: uuid.UUID,
        unit_id: uuid.UUID,
        tenancy_id: uuid.UUID,
        parts: list[tuple[str, Decimal]],
    ) -> None:
        """Reclassify a posted credit through a named template (rent_receipt and friends)."""

    def reverse_reclassification(self, entry_id: uuid.UUID) -> None: ...

    def release_advance_rent(
        self, tenancy_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        """Post `advance_rent_release`: advance liability to rental income."""

    def post_deposit_received(
        self, tenancy_id: uuid.UUID, entry_id: uuid.UUID | None, amount: Decimal, on: dt.date
    ) -> uuid.UUID: ...

    def post_deposit_settlement(self, posting: SettlementPosting) -> uuid.UUID: ...


@dataclass(frozen=True)
class PropertyLine:
    """One ledger line carrying the property tag (R5): income, expense or recovery."""

    entry_id: uuid.UUID
    kind: str  # income | expense | recovery
    category: str
    amount: Decimal
    on: dt.date
    unit_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Valuation:
    value: Decimal | None
    cost: Decimal | None
    source: str | None
    as_of: dt.date | None


class ReportingPort(Protocol):
    def property_lines(
        self, property_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[PropertyLine]: ...

    def loan_interest(self, property_id: uuid.UUID, start: dt.date, end: dt.date) -> Decimal: ...

    def valuation(self, asset_id: uuid.UUID, on: dt.date) -> Valuation: ...


class ObligationPort(Protocol):
    def create_refund_obligation(
        self, tenancy_id: uuid.UUID, amount: Decimal, due_on: dt.date, currency: str
    ) -> uuid.UUID: ...


class _Unavailable:
    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, item: str) -> object:
        def refuse(*args: object, **kwargs: object) -> object:
            raise PortUnavailable(f"The {self._name} integration is not connected yet")

        return refuse


_bound: dict[str, object] = {}


def bind(name: str, port: object | None) -> None:
    if port is None:
        _bound.pop(name, None)
    else:
        _bound[name] = port


def asset() -> AssetPort:
    return _bound.get("asset") or _Unavailable("asset register")  # type: ignore[return-value]


def ledger() -> LedgerPort:
    return _bound.get("ledger") or _Unavailable("ledger")  # type: ignore[return-value]


def reporting() -> ReportingPort:
    return _bound.get("reporting") or _Unavailable("reporting")  # type: ignore[return-value]


def obligations() -> ObligationPort:
    return _bound.get("obligations") or _Unavailable("bills")  # type: ignore[return-value]
