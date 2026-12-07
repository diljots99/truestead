"""Plain data types shared by the tax domain. No Django, no I/O (FR-023, import-linter)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

ZERO = Decimal("0")
REGIMES = ("old", "new")

# Fact status labels (FR-002, Principle II).
VERIFIED = "verified"
DERIVED = "derived"
INFERRED = "inferred"
OWNER_ENTERED = "owner_entered"
UNKNOWN = "unknown"

ENGINE_VERSION = "tax-engine-1"


@dataclass(frozen=True)
class SourceRef:
    module: str
    kind: str
    id: str
    label: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"module": self.module, "kind": self.kind, "id": self.id, "label": self.label}


@dataclass(frozen=True)
class SalaryItem:
    employer: str
    gross: Decimal
    status: str = VERIFIED
    projected: Decimal = ZERO  # part of `gross` still to come (not yet received)
    exemptions: Mapping[str, Decimal] = field(default_factory=dict)  # exemption id -> amount
    tds: Decimal = ZERO
    provisional: bool = False
    source_refs: tuple[SourceRef, ...] = ()


@dataclass(frozen=True)
class PropertyItem:
    label: str
    kind: str  # "self_occupied" | "let_out"
    rent_received: Decimal = ZERO
    municipal_tax: Decimal = ZERO
    interest_paid: Decimal = ZERO
    status: str = DERIVED
    source_refs: tuple[SourceRef, ...] = ()


@dataclass(frozen=True)
class GainItem:
    label: str
    asset_type: str
    acquired_on: str  # ISO date
    sold_on: str  # ISO date
    proceeds: Decimal
    cost: Decimal
    status: str = DERIVED
    source_refs: tuple[SourceRef, ...] = ()


@dataclass(frozen=True)
class IncomeItem:
    label: str
    kind: str  # "interest" | "dividend" | "other" | "business"
    amount: Decimal
    status: str = DERIVED
    projected: Decimal = ZERO
    tds: Decimal = ZERO
    source_refs: tuple[SourceRef, ...] = ()


@dataclass(frozen=True)
class DeductionItem:
    label: str
    kind: str  # qualifying kind or "unclassified"
    amount: Decimal
    section: str | None = None  # set when the owner confirmed it
    status: str = DERIVED
    source_refs: tuple[SourceRef, ...] = ()


@dataclass(frozen=True)
class LossItem:
    head: str  # "house_property" | "capital_gains" | "business"
    amount: Decimal  # positive number: the loss brought forward
    label: str = "Loss brought forward"


@dataclass(frozen=True)
class Facts:
    financial_year: int
    age: int | None = None
    salary: tuple[SalaryItem, ...] = ()
    properties: tuple[PropertyItem, ...] = ()
    gains: tuple[GainItem, ...] = ()
    income: tuple[IncomeItem, ...] = ()
    deductions: tuple[DeductionItem, ...] = ()
    losses: tuple[LossItem, ...] = ()
    exemption_inputs: Mapping[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class Line:
    id: str
    label: str
    section: str
    amount: Decimal
    status: str = DERIVED
    section_name: str = ""
    projected: Decimal = ZERO
    provisional: bool = False
    available: bool = True
    source_refs: tuple[SourceRef, ...] = ()

    @property
    def actual(self) -> Decimal:
        return self.amount - self.projected


@dataclass(frozen=True)
class Head:
    head: str
    total: Decimal
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Computation:
    regime: str
    heads: tuple[Head, ...]
    gross_total_income: Decimal
    deductions: tuple[Line, ...]
    taxable_income: Decimal
    special_rate_income: Decimal
    tax_before_rebate: Decimal
    rebate: Decimal
    surcharge: Decimal
    cess: Decimal
    total_tax: Decimal
    sections_applied: tuple[str, ...]
    carry_forward: Mapping[str, Decimal] = field(default_factory=dict)
    flags: tuple[str, ...] = ()
