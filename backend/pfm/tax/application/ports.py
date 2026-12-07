"""Read ports into other modules (OQ-3: tax defines what it needs; adapters live in
infrastructure/ports_impl). Tests use in-memory fakes. Ports return domain DTOs only, each with a
status and source references; tax never stores another module's facts (Principle I)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pfm.tax.domain.documents import AisDocument, Form16
from pfm.tax.domain.foreign import ForeignHolding
from pfm.tax.domain.reconcile import PlatformFact
from pfm.tax.domain.types import (
    DeductionItem,
    GainItem,
    IncomeItem,
    PropertyItem,
    SalaryItem,
    SourceRef,
)


@dataclass(frozen=True)
class LedgerEntryView:
    """A posted ledger transaction as the tax module may see it."""

    ref: SourceRef
    amount: Decimal
    posted_on: dt.date
    label: str = ""


@dataclass(frozen=True)
class TaxDeducted:
    """Tax deducted at source from one payer, with where we learned it."""

    kind: str  # tds_salary | tds_interest | tds_dividend | tds_other
    source_label: str
    amount: Decimal
    source: str  # form16 | ais | ledger | investments | deposits
    dedupe_key: str
    source_refs: tuple[SourceRef, ...] = ()


class LedgerFacts(Protocol):
    def salary(self, person_id: uuid.UUID, fy: int) -> list[SalaryItem]: ...
    def other_income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]: ...
    def deduction_payments(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]: ...
    def entry(self, ref: SourceRef) -> LedgerEntryView | None: ...
    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]: ...


class DepositFacts(Protocol):
    def interest(self, person_id: uuid.UUID, fy: int, basis: str) -> list[IncomeItem]: ...
    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]: ...
    def foreign_accounts(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]: ...
    def joint_unknown(self, person_id: uuid.UUID, fy: int) -> list[str]: ...


class LoanFacts(Protocol):
    def properties(self, person_id: uuid.UUID, fy: int) -> list[PropertyItem]: ...
    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]: ...
    def certificate_differences(self, person_id: uuid.UUID, fy: int) -> list[str]: ...


class InvestmentFacts(Protocol):
    def gains(self, person_id: uuid.UUID, fy: int) -> list[GainItem]: ...
    def income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]: ...
    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]: ...
    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]: ...
    def foreign_holdings(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]: ...
    def platform_facts(self, person_id: uuid.UUID, fy: int) -> list[PlatformFact]: ...


class TaxDocuments(Protocol):
    """Parsed documents the ingestion readers produced for a person and year."""

    def form16s(self, person_id: uuid.UUID, fy: int) -> list[Form16]: ...
    def read_ais(self, document_id: uuid.UUID, kind: str, fy: int) -> AisDocument | None: ...


class Obligations(Protocol):
    def upsert_expected(
        self, key: str, person_id: uuid.UUID, due_date: dt.date, amount: Decimal, label: str
    ) -> SourceRef: ...


class Forecast(Protocol):
    def projected_other_income(self, person_id: uuid.UUID, fy: int, as_of: dt.date) -> Decimal: ...


class PersonDirectory(Protocol):
    def exists(self, person_id: uuid.UUID) -> bool: ...
    def is_primary(self, person_id: uuid.UUID) -> bool: ...
    def name(self, person_id: uuid.UUID) -> str: ...


@dataclass
class Ports:
    ledger: LedgerFacts
    deposits: DepositFacts
    loans: LoanFacts
    investments: InvestmentFacts
    documents: TaxDocuments
    obligations: Obligations
    forecast: Forecast
    people: PersonDirectory


_ports: Ports | None = None


def set_ports(ports: Ports | None) -> None:
    global _ports
    _ports = ports


def get_ports() -> Ports:
    global _ports
    if _ports is None:
        from pfm.tax.infrastructure.ports_impl import build_default_ports

        _ports = build_default_ports()
    return _ports
