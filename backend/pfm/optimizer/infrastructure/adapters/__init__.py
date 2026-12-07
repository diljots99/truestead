"""Real adapters over other modules' application layers; fallbacks where none exists."""

from __future__ import annotations

from pfm.optimizer.application import ports


def default_ports() -> ports.Ports:
    from pfm.optimizer.infrastructure import fallbacks
    from pfm.optimizer.infrastructure.adapters import (
        card_balances,
        debt_health,
        forecast_low_path,
        liquidity,
        loan_book,
        loan_simulator,
        reminders,
    )

    return ports.Ports(
        simulator=loan_simulator.LoanSimulator(),
        loan_book=loan_book.LoanBook(),
        cards=card_balances.CardBalances(),
        emergency=fallbacks.ComputedEmergencyTarget(),
        growth=fallbacks.NoGrowthRates(),
        liquidity=liquidity.LiquidityTiers(),
        dues=liquidity.DueAmounts(),
        forecast=forecast_low_path.ForecastLowPath(),
        health=debt_health.DebtHealthSource(),
        tax=fallbacks.OwnerTaxContext(),
        reminders=reminders.Reminders(),
    )
