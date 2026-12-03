"""The net-worth contributor contract (F07, research R2): the items and ports that feed it.

Source modules (accounts now; cards, loans, investments, obligations later) describe what they hold
as `ValuedItem`s and register a contributor in `pfm.common.registry`. `pfm.networth` reads only this
module, so a source never imports the dashboard and the dashboard never imports a source.

All rupee amounts are exact `Decimal`s in INR. A value of `None` means Unknown and is never zero.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol, runtime_checkable


class Side(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"


class Kind(StrEnum):
    """The closed list of record kinds the balance sheet understands (data-model "Kinds")."""

    BANK_ACCOUNT = "bank_account"
    CASH = "cash"
    WALLET = "wallet"
    FIXED_DEPOSIT = "fixed_deposit"
    RECURRING_DEPOSIT = "recurring_deposit"
    LIQUID_FUND = "liquid_fund"
    MUTUAL_FUND = "mutual_fund"
    STOCK = "stock"
    ETF = "etf"
    CRYPTO = "crypto"
    FOREIGN_HOLDING = "foreign_holding"
    P2P_LENDING = "p2p_lending"
    EPF = "epf"
    PPF = "ppf"
    NPS = "nps"
    SGB = "sgb"
    GOLD_PHYSICAL = "gold_physical"
    GOLD_DIGITAL = "gold_digital"
    SILVER = "silver"
    RECEIVABLE_PERSON = "receivable_person"
    RECEIVABLE_COMPANY = "receivable_company"
    CARD_CREDIT_BALANCE = "card_credit_balance"
    VEHICLE = "vehicle"
    PROPERTY = "property"
    OTHER_ASSET = "other_asset"
    HOME_LOAN = "home_loan"
    VEHICLE_LOAN = "vehicle_loan"
    PERSONAL_LOAN = "personal_loan"
    GOLD_LOAN = "gold_loan"
    CREDIT_LINE = "credit_line"
    CARD_BILLED = "card_billed"
    CARD_UNBILLED = "card_unbilled"
    CARD_EMI_PRINCIPAL = "card_emi_principal"
    PRIVATE_LOAN_TAKEN = "private_loan_taken"
    OTHER_PAYABLE = "other_payable"


LIABILITY_KINDS = frozenset(
    {
        Kind.HOME_LOAN,
        Kind.VEHICLE_LOAN,
        Kind.PERSONAL_LOAN,
        Kind.GOLD_LOAN,
        Kind.CREDIT_LINE,
        Kind.CARD_BILLED,
        Kind.CARD_UNBILLED,
        Kind.CARD_EMI_PRINCIPAL,
        Kind.PRIVATE_LOAN_TAKEN,
        Kind.OTHER_PAYABLE,
    }
)
# kinds that carry a cost beside their value (FR-004)
INVESTMENT_KINDS = frozenset(
    {
        Kind.LIQUID_FUND,
        Kind.MUTUAL_FUND,
        Kind.STOCK,
        Kind.ETF,
        Kind.CRYPTO,
        Kind.FOREIGN_HOLDING,
        Kind.P2P_LENDING,
        Kind.SGB,
        Kind.GOLD_DIGITAL,
        Kind.GOLD_PHYSICAL,
        Kind.SILVER,
        Kind.EPF,
        Kind.PPF,
        Kind.NPS,
    }
)


class UnknownReason(StrEnum):
    NO_PUBLISHED_PRICE = "no_published_price"
    UNKNOWN_OUTSTANDING = "unknown_outstanding"
    UNKNOWN_OPENING_BALANCE = "unknown_opening_balance"
    NO_EXCHANGE_RATE = "no_exchange_rate"
    NO_VALUATION = "no_valuation"
    SOURCE_UNAVAILABLE = "source_unavailable"


class FactStatus(StrEnum):
    VERIFIED = "Verified"
    DERIVED = "Derived"
    INFERRED = "Inferred"
    UNKNOWN = "Unknown"


class ItemError(ValueError):
    """A contributor returned an item that breaks the contract."""


@dataclass(frozen=True)
class SourceRef:
    module: str
    kind: str
    id: str


@dataclass(frozen=True)
class ShareAmount:
    person_id: uuid.UUID
    legal_inr: Decimal
    responsibility_inr: Decimal


@dataclass(frozen=True)
class ValuedItem:
    """One asset or liability item. Invariants are checked on construction (data-model)."""

    item_id: uuid.UUID
    source: SourceRef
    side: Side
    kind: Kind
    label: str
    value_inr: Decimal | None
    unknown_reason: UnknownReason | None = None
    native_value: Decimal | None = None
    native_currency: str | None = None
    fx_rate: Decimal | None = None
    fx_rate_date: dt.date | None = None
    cost_inr: Decimal | None = None
    fact_status: FactStatus = FactStatus.DERIVED
    estimated: bool = False
    valuation_date: dt.date | None = None
    valuation_source: str = ""
    shares: tuple[ShareAmount, ...] = ()
    held_in_other_name: bool = False
    pledged: bool = False
    maturity_date: dt.date | None = None
    last_reconciled_through: dt.date | None = None
    missing_months: tuple[str, ...] = ()
    fix_link: str = ""

    def __post_init__(self) -> None:
        if (self.value_inr is None) != (self.unknown_reason is not None):
            raise ItemError("A value is missing exactly when a reason is given.")
        if self.fact_status is FactStatus.UNKNOWN and self.value_inr is not None:
            raise ItemError("An Unknown item has no value.")
        if (self.kind in LIABILITY_KINDS) != (self.side is Side.LIABILITY):
            raise ItemError("The kind does not belong on this side of the balance sheet.")
        if self.side is Side.LIABILITY and self.value_inr is not None and self.value_inr < 0:
            raise ItemError("A liability value is positive; the side carries the sign.")
        if self.cost_inr is not None and self.kind not in INVESTMENT_KINDS:
            raise ItemError("Only investments carry a cost.")
        if self.value_inr is not None and self.shares:
            for total in (
                sum((s.legal_inr for s in self.shares), Decimal(0)),
                sum((s.responsibility_inr for s in self.shares), Decimal(0)),
            ):
                if total != self.value_inr:
                    raise ItemError("Shares must add up to the item value on both bases.")
        foreign = self.native_currency and self.native_currency != "INR"
        if (
            foreign
            and self.value_inr is not None
            and (self.fx_rate is None or self.fx_rate_date is None)
        ):
            raise ItemError("A foreign-currency value needs its rate and the rate's date.")

    @property
    def is_unknown(self) -> bool:
        return self.value_inr is None

    def amount_for(self, basis: str, person: uuid.UUID | None) -> Decimal | None:
        """The item's value for a scope: the whole item (household) or one person's share."""
        if self.value_inr is None:
            return None
        if person is None:
            return self.value_inr
        for share in self.shares:
            if share.person_id == person:
                return share.legal_inr if basis == "legal" else share.responsibility_inr
        return Decimal(0)

    def involves(self, person: uuid.UUID | None) -> bool:
        """Whether the person holds any part of it (Unknown items carry no shares: always true)."""
        if person is None or not self.shares:
            return True
        return any(s.person_id == person for s in self.shares)


@dataclass(frozen=True)
class ChangeRef:
    """A record dated within a period but created after an instant (changed-since-viewed)."""

    kind: str
    id: str
    dated: dt.date
    created_at: dt.datetime
    entry_id: str | None = None


@dataclass(frozen=True)
class CoverageDeclaration:
    module: str
    kinds: frozenset[Kind]


@dataclass(frozen=True)
class Due:
    id: str
    label: str
    due_date: dt.date
    amount: Decimal | None
    link: str = ""
    billed_card: bool = False


@dataclass(frozen=True)
class PayrollMonth:
    """EPF/NPS/EPS amounts for one month; None means the slip or statement is missing."""

    month: str
    epf_employee: Decimal | None = None
    epf_employer: Decimal | None = None
    nps_employee: Decimal | None = None
    nps_employer: Decimal | None = None
    eps_employer: Decimal | None = None
    source_ref: str = ""
    fact_status: FactStatus = FactStatus.DERIVED


@dataclass(frozen=True)
class InvestmentFlow:
    month: str
    purchases_at_cost: Decimal
    sales_at_cost: Decimal


@dataclass(frozen=True)
class ForecastHeadline:
    projected_net_worth: Decimal
    projected_available_money: Decimal
    horizon_date: dt.date
    forecast_as_of: dt.date
    assumptions_link: str = ""


@dataclass(frozen=True)
class SharePct:
    legal_pct: Decimal
    responsibility_pct: Decimal


@runtime_checkable
class NetWorthContributor(Protocol):
    module: str

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]: ...

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]: ...

    def coverage(self) -> CoverageDeclaration: ...


@runtime_checkable
class AccountShareResolver(Protocol):
    def shares(
        self, ledger_account_ids: Sequence[uuid.UUID], dates: Sequence[dt.date]
    ) -> dict[tuple[uuid.UUID, dt.date], dict[uuid.UUID, SharePct]]: ...


@runtime_checkable
class ObligationSource(Protocol):
    def dues(self, from_date: dt.date, to_date: dt.date, scope: uuid.UUID | None) -> list[Due]: ...


@runtime_checkable
class PayrollContributionSource(Protocol):
    def contributions(
        self, months: Sequence[str], scope: uuid.UUID | None
    ) -> list[PayrollMonth]: ...


@runtime_checkable
class InvestmentFlowSource(Protocol):
    def flows(self, months: Sequence[str], scope: uuid.UUID | None) -> list[InvestmentFlow]: ...


@runtime_checkable
class ForecastHeadlineSource(Protocol):
    def headline(self, as_of: dt.date, months_ahead: int) -> ForecastHeadline | None: ...
