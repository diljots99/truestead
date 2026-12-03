"""Ports for features that have no plan in this tree yet (contracts/ingestion-port.md section 4).

`ObligationsPort` (F10) has a no-op adapter: F06 computes instalments made and missed itself and
says so on screen. `LoansPort` (F05) has a fake that returns an id-only summary. Replace both when
F10 and F05 land (T144, T145).
"""

from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class SipObligation:
    plan_id: uuid.UUID
    holding_name: str
    amount: Decimal
    day_of_month: int


class ObligationsPort(Protocol):
    def sync_sip(self, plan: SipObligation) -> uuid.UUID | None: ...

    def status(self, obligation_id: uuid.UUID) -> str | None: ...


class NoOpObligations:
    """Until F10 exists: nothing is created, and the SIP screen says it computes status itself."""

    note = "Instalment status is computed by the investments module until bills are available."

    def sync_sip(self, plan: SipObligation) -> uuid.UUID | None:
        return None

    def status(self, obligation_id: uuid.UUID) -> str | None:
        return None


@dataclass(frozen=True)
class LoanSummary:
    loan_id: uuid.UUID
    name: str


class LoansPort(Protocol):
    def loan_summary(self, loan_id: uuid.UUID) -> LoanSummary | None: ...


class FakeLoans:
    """Until F05 exists: any loan id is accepted and shown by id only."""

    def loan_summary(self, loan_id: uuid.UUID) -> LoanSummary | None:
        return LoanSummary(loan_id, f"Loan {str(loan_id)[:8]}")


_obligations: ObligationsPort = NoOpObligations()
_loans: LoansPort = FakeLoans()


def obligations() -> ObligationsPort:
    return _obligations


def loans() -> LoansPort:
    return _loans


def set_obligations(port: ObligationsPort) -> None:
    global _obligations
    _obligations = port


def set_loans(port: LoansPort) -> None:
    global _loans
    _loans = port


class FxRatesPort(Protocol):
    """INR per unit of a currency on or before a date (F02 ExchangeRate when it exists)."""

    def rate_on(self, currency: str, on: datetime.date) -> Decimal | None: ...


class NullFxRates:
    """No rate source in this tree: foreign holdings show an Unknown INR value, never a guess."""

    def rate_on(self, currency: str, on: datetime.date) -> Decimal | None:
        return Decimal(1) if currency == "INR" else None


_fx: FxRatesPort = NullFxRates()


def fx_rates() -> FxRatesPort:
    return _fx


def set_fx_rates(port: FxRatesPort) -> None:
    global _fx
    _fx = port
