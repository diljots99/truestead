"""Ports to other modules (contracts/module-ports.md). Frozen DTOs only; no model crosses a port.

Real adapters live in `infrastructure.adapters`; tests install fakes with `set_ports`. Features that
are not built yet (F10 obligations alerts, F15 assets, F03 readers, F05 loans, F07 income) have stub
adapters that answer Unknown or nothing, so insurance works without them.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True)
class EntryView:
    id: uuid.UUID
    entry_date: dt.date
    description: str
    amount: Decimal
    posted: bool
    kind: str = "expense"


@dataclass(frozen=True)
class AssetRef:
    id: uuid.UUID
    label: str
    asset_type: str
    holder_person_id: uuid.UUID | None = None


@dataclass(frozen=True)
class PersonRef:
    id: uuid.UUID
    name: str
    relationship: str | None
    in_household: bool = True


@dataclass(frozen=True)
class ReaderResult:
    fields: dict[str, Any]
    reader: str
    confidence: str = "low"


@dataclass(frozen=True)
class AlertSpec:
    """What F10 receives: names the insurer and type and the date, never a number or an amount."""

    type: str
    dedupe_key: str
    policy_ref: str
    due_date: dt.date


@dataclass(frozen=True)
class ObligationSpec:
    title: str
    kind: str  # insurance_premium | insurance_renewal
    due_date: dt.date
    amount: Decimal | None
    payer_person_id: uuid.UUID | None
    reminder_offsets: tuple[int, ...]
    back_reference: str


class LedgerPort(Protocol):
    def create_policy_asset_account(
        self, policy_id: uuid.UUID, name: str, holders: list[uuid.UUID]
    ) -> uuid.UUID: ...
    def reclassify_to_policy_asset(
        self, entry_id: uuid.UUID, account_id: uuid.UUID
    ) -> uuid.UUID: ...
    def post_claim_receivable(
        self, claim_id: uuid.UUID, on: dt.date, amount: Decimal
    ) -> uuid.UUID: ...
    def post_claim_settlement(
        self, claim_id: uuid.UUID, credit_entry_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID: ...
    def post_claim_writeback(
        self, claim_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID: ...
    def post_policy_proceeds(
        self,
        policy_account_id: uuid.UUID,
        receiving_entry_id: uuid.UUID,
        cost: Decimal,
        proceeds: Decimal,
    ) -> list[uuid.UUID]: ...
    def get_entry(self, entry_id: uuid.UUID) -> EntryView | None: ...
    def account_balance(self, account_id: uuid.UUID, as_of: dt.date) -> Decimal: ...
    def candidate_entries(
        self, window: tuple[dt.date, dt.date], text: str, amount: Decimal, tolerance: Decimal
    ) -> list[EntryView]: ...
    def close_account(self, account_id: uuid.UUID) -> None: ...


class ObligationsPort(Protocol):
    def upsert_obligation(self, spec: ObligationSpec) -> uuid.UUID | None: ...
    def raise_alert(self, alert: AlertSpec) -> None: ...
    def cancel_alerts(self, dedupe_prefix: str) -> None: ...


class DocumentsPort(Protocol):
    def link(self, document_id: uuid.UUID, policy_id: uuid.UUID) -> None: ...


class AssetsPort(Protocol):
    def list_assets(self) -> list[AssetRef]: ...
    def get_asset(self, asset_id: uuid.UUID) -> AssetRef | None: ...


class ReaderPort(Protocol):
    def read(self, document_id: uuid.UUID, kind: str) -> ReaderResult | None: ...


class LoansPort(Protocol):
    def outstanding_for_owner(self, as_of: dt.date) -> Decimal | None: ...


class IncomePort(Protocol):
    def annual_income(self, person_id: uuid.UUID | None, as_of: dt.date) -> Decimal | None: ...


class PeoplePort(Protocol):
    def get_person(self, person_id: uuid.UUID) -> PersonRef | None: ...
    def list_people(self) -> list[PersonRef]: ...
    def birth_date(self, person_id: uuid.UUID) -> dt.date | None: ...


@dataclass
class Ports:
    ledger: LedgerPort
    obligations: ObligationsPort
    documents: DocumentsPort
    assets: AssetsPort
    reader: ReaderPort
    loans: LoansPort
    income: IncomePort
    people: PeoplePort
    extra: dict[str, Any] = field(default_factory=dict)


_ports: Ports | None = None


def set_ports(ports: Ports | None) -> None:
    global _ports
    _ports = ports


def get_ports() -> Ports:
    global _ports
    if _ports is None:
        from pfm.insurance.infrastructure.adapters.wiring import default_ports

        _ports = default_ports()
    return _ports
