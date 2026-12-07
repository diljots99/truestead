"""Builders and the simulator for optimizer tests.

The simulator is F05's real pure function (`pfm.loans.application.simulator`) behind the port, so
the optimizer is tested against exactly the arithmetic it will use. `ScriptedSimulator` is a
contract fake for tests that need a loan to be unworkable.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from pfm.optimizer.domain.model import (
    AssetHolding,
    DebtHealth,
    Dues,
    Emergency,
    Forecast,
    InputSnapshot,
    Liquidity,
    LoanState,
    LowPoint,
    Restrictions,
    SimResult,
    SimulationUnavailable,
    Tax,
    TaxLimit,
    TaxPerson,
)
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator

D = Decimal
AS_OF = dt.date(2026, 12, 1)
PERSON = "00000000-0000-0000-0000-0000000000a1"


def sim_state(
    outstanding: str,
    rate_pct: str,
    months: int,
    *,
    charge: dict[str, Any] | None = None,
    emi_day: int = 5,
    paid_this_year: str = "0",
) -> dict[str, Any]:
    return {
        "outstanding": outstanding,
        "as_of": AS_OF.isoformat(),
        "terms": [
            {
                "effective_from": AS_OF.isoformat(),
                "annual_rate": rate_pct,
                "emi": None,
                "tenure_months": months,
            }
        ],
        "emi_day": emi_day,
        "method": "monthly_reducing",
        "emi_up": False,
        "charge_rule": charge or {},
        "paid_this_year": paid_this_year,
    }


def make_loan(
    loan_id: str,
    outstanding: str,
    rate_pct: str,
    months: int,
    *,
    kind: str = "loan",
    charge_pct: str | None = None,
    gst_pct: str = "18",
    tax_category: str = "none",
    restrictions: Restrictions | None = None,
    share: Decimal | None = D(1),
    data_status: str = "current",
    person_id: str | None = PERSON,
    label: str | None = None,
) -> LoanState:
    charge = (
        {
            "percent": charge_pct,
            "tax_percent": gst_pct,
            "free_amount_per_year": None,
            "minimum_charge": None,
        }
        if charge_pct is not None
        else {}
    )
    state = sim_state(outstanding, rate_pct, months, charge=charge)
    first = LoanSimulator().simulate(state, [], "tenure")
    return LoanState(
        loan_id=loan_id,
        kind=kind,
        label=label or f"Loan {loan_id}",
        outstanding_principal=D(outstanding),
        nominal_rate=D(rate_pct) / 100,
        emi=first.first_emi,
        remaining_months=months,
        simulator_state=state,
        responsibility_share=share,
        charge_rate=None if charge_pct is None else D(charge_pct) / 100,
        gst_rate=D(gst_pct) / 100 if charge_pct is not None else D(0),
        restrictions=restrictions or Restrictions(),
        tax_category=tax_category,
        person_id=person_id,
        data_status=data_status,
    )


def household_loans() -> tuple[LoanState, ...]:
    return (
        make_loan("a-home", "2000000", "8.5", 180, tax_category="home_loan_self_occupied"),
        make_loan("b-personal", "300000", "13.5", 36, charge_pct="2"),
        make_loan("c-card", "150000", "15", 12, kind="card_emi"),
        make_loan("d-gold", "400000", "9", 24),
    )


def tax_old(marginal: str | None = "0.30", regime: str = "old") -> Tax:
    return Tax(
        persons=(TaxPerson(PERSON, regime, None if marginal is None else D(marginal), D(50000)),),
        limits=(TaxLimit("home_loan_self_occupied", "old", D(200000)),),
        source="owner_entered",
    )


def snapshot(
    loans: Sequence[LoanState] | None = None,
    *,
    available: str | None = "950000",
    notice: str | None = "0",
    emergency: str | None = "654690",
    dues: str | None = "95000",
    forecast: Forecast | None = None,
    tax: Tax | None = None,
    alternative: str | None = None,
    debt: DebtHealth | None = None,
) -> InputSnapshot:
    return InputSnapshot(
        as_of=AS_OF,
        loans=tuple(household_loans() if loans is None else loans),
        liquidity=Liquidity(
            None if available is None else D(available),
            None if notice is None else D(notice),
            holdings=(AssetHolding("equity", D(100000), D("0.12")),),
        ),
        emergency=Emergency(None if emergency is None else D(emergency), 6, "goal"),
        dues=Dues(None if dues is None else D(dues)),
        forecast=forecast or Forecast("unchecked", reason="Not checked."),
        tax=tax if tax is not None else tax_old(),
        debt_health=debt or DebtHealth("current", D(200000), D(60000)),
        alternative_default=None if alternative is None else D(alternative),
    )


def checked_forecast(*points: tuple[dt.date, str, str], surplus: Sequence[str] = ()) -> Forecast:
    start = dt.date(2027, 1, 1)
    months = tuple(
        (dt.date(start.year + (start.month - 1 + i) // 12, (start.month - 1 + i) % 12 + 1, 1), D(s))
        for i, s in enumerate(surplus)
    )
    return Forecast(
        "checked",
        tuple(LowPoint(d, D(b), D(m)) for d, b, m in points),
        months,
        D(80000),
    )


class ScriptedSimulator:
    """Delegates to the real simulator but fails for the loans listed."""

    def __init__(
        self,
        broken_baseline: set[str] = frozenset(),
        broken_prepay: set[str] = frozenset(),
        broken_over: Decimal | None = None,
    ) -> None:  # type: ignore[assignment]
        self.real = LoanSimulator()
        self.broken_baseline = broken_baseline
        self.broken_prepay = broken_prepay
        self.broken_over = broken_over

    def simulate(
        self, state: dict[str, Any], prepayments: Sequence[tuple[dt.date, Decimal]], option: str
    ) -> SimResult:
        key = state["outstanding"]
        if key in self.broken_baseline and not prepayments:
            raise SimulationUnavailable("The interest rate isn't recorded.")
        if key in self.broken_prepay and prepayments:
            raise SimulationUnavailable("No schedule.")
        if self.broken_over is not None and any(a > self.broken_over for _, a in prepayments):
            raise SimulationUnavailable("Too large to work out.")
        return self.real.simulate(state, prepayments, option)
