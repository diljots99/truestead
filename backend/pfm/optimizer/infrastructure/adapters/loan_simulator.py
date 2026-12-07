"""LoanSimulator port over F05's public pure simulator (`pfm.loans.application.simulator`)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from pfm.loans.application import simulator as loans_sim
from pfm.loans.application.errors import InputsUnknown
from pfm.optimizer.domain.model import SimResult, SimRow, SimulationUnavailable


class LoanSimulator:
    def simulate(
        self, state: dict[str, Any], prepayments: Sequence[tuple[dt.date, Decimal]], option: str
    ) -> SimResult:
        try:
            result = loans_sim.simulate_state(
                state, [loans_sim.Prepayment(d, a) for d, a in prepayments], option
            )
        except InputsUnknown as exc:
            raise SimulationUnavailable(str(exc)) from exc
        s = result.simulation
        return SimResult(
            rows=tuple(
                SimRow(r.due_date, r.interest, r.principal, r.closing, r.emi) for r in s.rows
            ),
            end_date=s.end_date,
            total_interest=s.total_interest,
            baseline_end=s.baseline_end,
            baseline_interest=s.baseline_interest,
            interest_saved=s.interest_saved,
            first_emi=s.first_emi,
            new_emi=s.new_emi,
            charge=result.charge,
            charge_known=result.charge_known,
            overpaid=s.overpaid,
        )
