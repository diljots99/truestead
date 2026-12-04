"""Monthly-extra mode: a fixed extra every month, with rollover of freed EMIs (research R10).

Loans are coupled through rollover, so they are worked in the strategy's order. Each target loan
is simulated with one prepayment per EMI date (the pool for that month); when it closes, its EMI
and the unused part of the pool move on to the next target. All amortisation is the simulator's.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.optimizer.domain import cost
from pfm.optimizer.domain.model import (
    REDUCE_TENURE,
    ZERO,
    Allocation,
    MonthFlag,
    SimResult,
    q2,
)
from pfm.optimizer.domain.strategies import Context

FORECAST_MONTHS = 12


def _closed_on(sim: SimResult) -> dt.date | None:
    return sim.end_date if sim.closed else None


def run(
    ctx: Context, order: Sequence[str], extra: Decimal, rollover: bool
) -> tuple[tuple[Allocation, ...], dict[str, SimResult]]:
    """Allocations (total extra paid to each loan) and each loan's final simulation."""
    as_of = ctx.snapshot.as_of
    final: dict[str, SimResult] = {i: ctx.base(i) for i in order}
    targets = [i for i in order if ctx.usable(i)]
    allocations: list[Allocation] = []
    active_from = as_of
    carry: dict[dt.date, Decimal] = {}
    for loan_id in targets:
        loan = ctx.loans[loan_id]
        base = ctx.base(loan_id)
        pays: list[tuple[dt.date, Decimal]] = []
        for row in base.rows:
            if row.due_date < active_from:
                continue
            due_now = [d for d in carry if d <= row.due_date]
            pool = extra + sum((carry.pop(d) for d in due_now), start=ZERO)
            if rollover:
                for other in order:
                    if other == loan_id:
                        continue
                    done = _closed_on(final[other])
                    if done is not None and done < row.due_date:
                        pool += ctx.loans[other].emi
            pays.append((row.due_date, q2(pool)))
        if not pays:
            continue
        sim = ctx.simulator.simulate(loan.simulator_state, pays, cost.sim_option(REDUCE_TENURE))
        final[loan_id] = sim
        end = sim.end_date or as_of
        applied = sum((amount for day, amount in pays if day <= end), start=ZERO) - sim.overpaid
        closes = sim.closed and end < (base.end_date or end)
        if closes:
            active_from = end
            carry[end] = carry.get(end, ZERO) + sim.overpaid
        net = sim.interest_saved - sim.charge
        allocations.append(
            Allocation(
                loan_id=loan_id,
                amount=q2(applied),
                charge=q2(sim.charge),
                option=REDUCE_TENURE,
                closes_loan=closes,
                new_payoff_date=sim.end_date,
                new_emi=sim.new_emi,
                interest_saved=q2(net),
                tax_effect=ZERO,
            )
        )
    return tuple(allocations), final


def flags(
    as_of: dt.date, extra: Decimal, surplus: Sequence[tuple[dt.date, Decimal]]
) -> tuple[MonthFlag, ...]:
    """Months over the forecast surplus are flagged; months it does not cover are "not checked"."""
    out = []
    for i in range(FORECAST_MONTHS):
        month = _month_start(as_of, i + 1)
        known = next((s for d, s in surplus if d == month), None)
        if known is None:
            out.append(MonthFlag(month, "not_checked"))
        elif extra > known:
            out.append(MonthFlag(month, "shortfall"))
    return tuple(out)


def _month_start(day: dt.date, ahead: int) -> dt.date:
    index = day.year * 12 + day.month - 1 + ahead
    return dt.date(index // 12, index % 12 + 1, 1)
