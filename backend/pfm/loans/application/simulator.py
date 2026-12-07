"""The loans public simulator: several prepayments on one loan, month by month (F13 plan Q1).

`simulate_state` is pure: it takes a plain-data loan state (strings, dates as ISO text) and
returns the schedule, so a caller that stored the state can reproduce the result later without
the database. `state_for` builds that state for a real loan. Nothing here writes anything.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.accounts.application.loan_port import LoanAccount
from pfm.loans.application import repayments, schedule
from pfm.loans.application.errors import InputsUnknown
from pfm.loans.domain import simulation as sim
from pfm.loans.domain.amortisation import ScheduleError, TermSpec
from pfm.loans.domain.simulation import Prepayment, Simulation
from pfm.loans.domain.values import ChargeRule
from pfm.loans.infrastructure.models import Loan

__all__ = ["Prepayment", "SimulationResult", "charge_for", "simulate_state", "state_for"]


@dataclass(frozen=True)
class SimulationResult:
    simulation: Simulation
    charge: Decimal  # prepayment charges plus tax on them, for all prepayments
    charge_known: bool


def _dec(value: Any) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _terms(state: dict[str, Any]) -> list[TermSpec]:
    return [
        TermSpec(
            dt.date.fromisoformat(t["effective_from"]),
            Decimal(t["annual_rate"]),
            _dec(t.get("emi")),
            t.get("tenure_months"),
        )
        for t in state["terms"]
    ]


def charge_for(state: dict[str, Any], amount: Decimal, already: Decimal = Decimal(0)) -> Decimal:
    """Charge plus tax on one prepayment of `amount`; 0 when the lender's rule is unknown."""
    rule = ChargeRule.from_json(state.get("charge_rule"))
    charge, tax = rule.charge_on(amount, Decimal(state.get("paid_this_year", "0")) + already)
    return charge + tax


def simulate_state(
    state: dict[str, Any], prepayments: Sequence[Prepayment], option: str
) -> SimulationResult:
    """`option` is "tenure" (keep the EMI) or "emi" (keep the end date)."""
    try:
        result = sim.simulate(
            outstanding=Decimal(state["outstanding"]),
            as_of=dt.date.fromisoformat(state["as_of"]),
            terms=_terms(state),
            emi_day=int(state["emi_day"]),
            method=state["method"],
            emi_up=bool(state["emi_up"]),
            prepayments=prepayments,
            option=option,
        )
    except ScheduleError as exc:
        raise InputsUnknown(str(exc)) from exc
    total = Decimal(0)
    done = Decimal(0)
    for p in sorted(prepayments, key=lambda p: p.on):
        total += charge_for(state, p.amount, done)
        done += p.amount
    return SimulationResult(result, total, ChargeRule.from_json(state.get("charge_rule")).known)


def state_for(
    loan: Loan, account: LoanAccount, outstanding: Decimal, on: dt.date
) -> dict[str, Any]:
    """The plain-data state the simulator needs, for a loan with a fixed EMI schedule."""
    if loan.repayment_pattern != Loan.Pattern.EMI or loan.emi_day is None:
        raise InputsUnknown("This loan has no fixed EMI schedule to work from.")
    specs = schedule.projection_terms(loan, on)
    if specs is None:
        raise InputsUnknown("The interest rate isn't recorded, so this can't be worked out.")
    return {
        "outstanding": str(outstanding),
        "as_of": on.isoformat(),
        "terms": [
            {
                "effective_from": t.effective_from.isoformat(),
                "annual_rate": str(t.annual_rate),
                "emi": None if t.emi is None else str(t.emi),
                "tenure_months": t.tenure_months,
            }
            for t in specs
        ],
        "emi_day": loan.emi_day,
        "method": loan.interest_method,
        "emi_up": loan.emi_rounding == "up",
        "charge_rule": ChargeRule.from_json(loan.prepayment_charge_rule).to_json(),
        "paid_this_year": str(repayments.paid_this_year(loan, on)),
    }
