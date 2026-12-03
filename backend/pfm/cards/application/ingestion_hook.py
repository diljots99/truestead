"""Plug cards into F03's card statement hook (OQ-3).

F03 reads only totals from a card statement (previous balance, purchases, payments, total due), so
this adapter records the summary with an unknown breakdown, no due date and no minimum: Unknown,
never invented. The owner completes a bill with the manual entry, which supersedes it.
"""

from __future__ import annotations

import uuid
from typing import Any

from pfm.cards.application import statements
from pfm.cards.application.dto import CardSummary, DocumentRef
from pfm.cards.application.errors import IdentityFailed
from pfm.cards.application.statements import ZERO
from pfm.ingestion.application import card_summary as hook


def _convert(summary: hook.CardSummary) -> CardSummary | None:
    if summary.statement_date is None:
        return None
    return CardSummary(
        statement_date=summary.statement_date,
        opening=summary.previous_balance,
        purchases=summary.purchases,
        emis_billed=ZERO,
        interest=ZERO,
        fees=ZERO,
        taxes=ZERO,
        payments_credits=summary.payments,
        total_due=summary.total_amount_due,
        period_start=summary.period_start,
        period_end=summary.period_end,
        breakdown_known=False,
    )


def check(account_id: uuid.UUID, summary: hook.CardSummary) -> hook.SummaryCheck:
    converted = _convert(summary)
    if converted is None:
        return hook.SummaryCheck(True)
    result = statements.check_summary(account_id, converted)
    return hook.SummaryCheck(result.balanced, result.computed_total, result.difference)


def record(
    account_id: uuid.UUID,
    summary: hook.CardSummary,
    document_id: uuid.UUID,
    entry_ids: list[uuid.UUID],
) -> Any:
    converted = _convert(summary)
    if converted is None:
        return None
    try:
        return statements.record_statement(
            account_id, converted, DocumentRef(document_id), entry_ids
        )
    except IdentityFailed as failure:
        return failure  # F03 may read it; nothing was recorded


def register() -> None:
    hook.register(check, record)
