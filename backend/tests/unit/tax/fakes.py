"""In-memory fake adapters for every tax port (T018). Configure with plain attributes."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.tax.application.ports import LedgerEntryView, Ports, TaxDeducted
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


@dataclass
class FakeLedger:
    salary_rows: list[SalaryItem] = field(default_factory=list)
    other: list[IncomeItem] = field(default_factory=list)
    deduction_rows: list[DeductionItem] = field(default_factory=list)
    tds: list[TaxDeducted] = field(default_factory=list)
    entries: dict[str, LedgerEntryView] = field(default_factory=dict)

    def salary(self, person_id: uuid.UUID, fy: int) -> list[SalaryItem]:
        return list(self.salary_rows)

    def other_income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]:
        return list(self.other)

    def deduction_payments(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        return list(self.deduction_rows)

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        return list(self.tds)

    def entry(self, ref: SourceRef) -> LedgerEntryView | None:
        return self.entries.get(f"{ref.module}:{ref.kind}:{ref.id}")

    def add_entry(self, id_: str, amount: int, on: dt.date) -> SourceRef:
        ref = SourceRef("ledger", "entry", id_)
        self.entries[f"ledger:entry:{id_}"] = LedgerEntryView(ref, Decimal(amount), on, "payment")
        return ref


@dataclass
class FakeDeposits:
    interest_rows: list[IncomeItem] = field(default_factory=list)
    tds: list[TaxDeducted] = field(default_factory=list)
    foreign: list[ForeignHolding] = field(default_factory=list)
    joint: list[str] = field(default_factory=list)

    def interest(self, person_id: uuid.UUID, fy: int, basis: str) -> list[IncomeItem]:
        return list(self.interest_rows)

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        return list(self.tds)

    def foreign_accounts(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]:
        return list(self.foreign)

    def joint_unknown(self, person_id: uuid.UUID, fy: int) -> list[str]:
        return list(self.joint)


@dataclass
class FakeLoans:
    property_rows: list[PropertyItem] = field(default_factory=list)
    deduction_rows: list[DeductionItem] = field(default_factory=list)
    differences: list[str] = field(default_factory=list)

    def properties(self, person_id: uuid.UUID, fy: int) -> list[PropertyItem]:
        return list(self.property_rows)

    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        return list(self.deduction_rows)

    def certificate_differences(self, person_id: uuid.UUID, fy: int) -> list[str]:
        return list(self.differences)


@dataclass
class FakeInvestments:
    gain_rows: list[GainItem] = field(default_factory=list)
    income_rows: list[IncomeItem] = field(default_factory=list)
    deduction_rows: list[DeductionItem] = field(default_factory=list)
    tds: list[TaxDeducted] = field(default_factory=list)
    foreign: list[ForeignHolding] = field(default_factory=list)
    platform: list[PlatformFact] = field(default_factory=list)

    def gains(self, person_id: uuid.UUID, fy: int) -> list[GainItem]:
        return list(self.gain_rows)

    def income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]:
        return list(self.income_rows)

    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        return list(self.deduction_rows)

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        return list(self.tds)

    def foreign_holdings(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]:
        return list(self.foreign)

    def platform_facts(self, person_id: uuid.UUID, fy: int) -> list[PlatformFact]:
        return list(self.platform)


@dataclass
class FakeDocuments:
    forms: list[Form16] = field(default_factory=list)
    ais_docs: dict[uuid.UUID, AisDocument] = field(default_factory=dict)

    def form16s(self, person_id: uuid.UUID, fy: int) -> list[Form16]:
        return list(self.forms)

    def read_ais(self, document_id: uuid.UUID, kind: str, fy: int) -> AisDocument | None:
        return self.ais_docs.get(document_id)


@dataclass
class FakeObligations:
    created: dict[str, SourceRef] = field(default_factory=dict)
    calls: int = 0

    def upsert_expected(
        self, key: str, person_id: uuid.UUID, due_date: dt.date, amount: Decimal, label: str
    ) -> SourceRef:
        self.calls += 1
        return self.created.setdefault(
            key, SourceRef("obligations", "obligation", f"ob-{len(self.created)}")
        )


@dataclass
class FakeForecast:
    projected: Decimal = Decimal(0)

    def projected_other_income(self, person_id: uuid.UUID, fy: int, as_of: dt.date) -> Decimal:
        return self.projected


@dataclass
class FakePeople:
    known: set[uuid.UUID] = field(default_factory=set)
    primary: set[uuid.UUID] = field(default_factory=set)

    def exists(self, person_id: uuid.UUID) -> bool:
        return person_id in self.known

    def is_primary(self, person_id: uuid.UUID) -> bool:
        return person_id in self.primary

    def name(self, person_id: uuid.UUID) -> str:
        return "Person"


def make_ports(*people: uuid.UUID) -> Ports:
    return Ports(
        FakeLedger(),
        FakeDeposits(),
        FakeLoans(),
        FakeInvestments(),
        FakeDocuments(),
        FakeObligations(),
        FakeForecast(),
        FakePeople(set(people), set(people[:1])),
    )
