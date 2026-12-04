"""Plain-language sentences for every unknown reason (FR-007). No amounts are put in them."""

from __future__ import annotations

from pfm.health.domain.types import Reason

MESSAGES: dict[Reason, str] = {
    Reason.NO_INCOME: "There is no income recorded for these months, so this cannot be worked out.",
    Reason.NO_ASSETS: "There is nothing recorded yet to measure this against.",
    Reason.NO_INVESTMENT_VALUATIONS: (
        "Some investments have no recorded value, so their share of your assets is unknown."
    ),
    Reason.LOAN_EMI_UNKNOWN: "A loan has no recorded instalment amount, so repayments are unknown.",
    Reason.NO_TARGETS_SET: "No insurance cover targets are set, so cover cannot be compared.",
    Reason.NO_CREDIT_REPORT: "No credit report is recorded yet.",
    Reason.NO_ACTIVE_GOALS: "There are no active goals to measure.",
    Reason.PROVIDER_NOT_AVAILABLE: "This part of the platform is not available yet.",
}


def message(reason: Reason) -> str:
    return MESSAGES[reason]
