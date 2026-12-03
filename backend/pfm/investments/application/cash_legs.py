"""Cash-leg matching (research R3): an investment event posts one side against Investment cash in
transit; the bank line that arrives later is reclassified onto the same account so it nets to
zero and nothing counts as spending twice. A sole exact amount-and-date candidate links by
itself (marked, undoable); everything else is a proposal for the owner.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application import investments_port as accounts_side
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.identity.application.membership import Actor, current_tenant
from pfm.investments.application import portfolio
from pfm.investments.application.errors import InvalidTransaction
from pfm.investments.infrastructure.models import InvestmentTransaction
from pfm.ledger.application import investments_port as ledger

OUTFLOW_TYPES = frozenset(
    ["purchase", "sip_instalment", "rights", "contribution_employee", "contribution_employer"]
)


@dataclass(frozen=True)
class Proposal:
    transaction: InvestmentTransaction
    candidates: list[accounts_side.BankLineCandidate]

    @property
    def auto_linkable(self) -> bool:
        return (
            len(self.candidates) == 1
            and self.candidates[0].entry_date == self.transaction.trade_date
        )


def _outflow(txn: InvestmentTransaction) -> bool:
    return txn.type in OUTFLOW_TYPES


def _amount(txn: InvestmentTransaction, currency: str) -> Money:
    return Money(txn.net_amount or Decimal(0), currency)


def pending(actor: Actor) -> list[InvestmentTransaction]:
    visible = {h.id for h in _visible(actor)}
    rows = InvestmentTransaction.objects.filter(
        cash_leg_status="pending_match", journal_entry_id__isnull=False
    ).order_by("trade_date", "id")
    return [r for r in rows if r.holding_id in visible]


def _visible(actor: Actor) -> list[Any]:
    from pfm.investments.application import holdings

    return holdings.visible_holdings(actor)


def proposals(actor: Actor) -> list[Proposal]:
    result: list[Proposal] = []
    for txn in pending(actor):
        currency = txn.holding.currency
        found = accounts_side.match_candidates(
            amount=_amount(txn, currency), on=txn.trade_date, outflow=_outflow(txn)
        )
        result.append(Proposal(txn, found))
    return result


@transaction.atomic
def link(
    actor: Actor,
    audit: AuditActor,
    txn: InvestmentTransaction,
    entry_id: uuid.UUID,
    line_no: int,
    *,
    auto: bool = False,
) -> InvestmentTransaction:
    if txn.cash_leg_status != "pending_match":
        raise InvalidTransaction("This cash leg is already settled.")
    moved = ledger.reclassify_to_invest_transit(
        actor,
        entry_id,
        line_no,
        "matched to an investment",
        ledger.derived_context(audit, "investment cash-leg match"),
    )
    txn.cash_leg_status = "matched"
    txn.counterpart_entry_id = moved
    txn.save(update_fields=["cash_leg_status", "counterpart_entry_id"])
    record_audit(
        audit,
        "cash_leg_match",
        "investment_transaction",
        txn.id,
        after={"entry": str(entry_id), "auto": auto, "moved_entry": str(moved)},
    )
    return txn


def auto_link(actor: Actor, audit: AuditActor) -> int:
    """Link every cash leg that has exactly one exact candidate on the same day."""
    linked = 0
    for proposal in proposals(actor):
        if proposal.auto_linkable:
            only = proposal.candidates[0]
            link(actor, audit, proposal.transaction, only.entry_id, only.other_line_no, auto=True)
            linked += 1
    return linked


@transaction.atomic
def undo(actor: Actor, audit: AuditActor, txn: InvestmentTransaction) -> InvestmentTransaction:
    if txn.cash_leg_status != "matched" or txn.counterpart_entry_id is None:
        raise InvalidTransaction("There is no match to undo.")
    ledger.reverse_entry(
        actor,
        txn.counterpart_entry_id,
        "undo investment match",
        ledger.derived_context(audit, "undo match"),
    )
    txn.cash_leg_status = "pending_match"
    txn.counterpart_entry_id = None
    txn.save(update_fields=["cash_leg_status", "counterpart_entry_id"])
    record_audit(audit, "cash_leg_undo", "investment_transaction", txn.id)
    return txn


@transaction.atomic
def fund_untracked(
    actor: Actor, audit: AuditActor, txn: InvestmentTransaction
) -> InvestmentTransaction:
    """The money moved outside what is tracked: balance the transit line against the documented
    equity account, and show it as a gap (R3)."""
    if txn.cash_leg_status != "pending_match":
        raise InvalidTransaction("This cash leg is already settled.")
    equity = "SYS-UNTRACKED-FUNDING"
    entry = ledger.post_event(
        "investment_untracked_funding",
        on=txn.trade_date,
        description=f"{txn.holding.display_name}: funded from an untracked source",
        ctx=ledger.derived_context(audit, "investment funded from untracked source"),
        amount=_amount(txn, txn.holding.currency),
        transit="SYS-INVEST-TRANSIT",
        equity=equity,
        outflow=_outflow(txn),
    )
    txn.cash_leg_status = "funded_untracked"
    txn.counterpart_entry_id = entry
    txn.save(update_fields=["cash_leg_status", "counterpart_entry_id"])
    record_audit(audit, "cash_leg_untracked", "investment_transaction", txn.id)
    return txn


def unmatched_older_than(days: int | None = None) -> list[InvestmentTransaction]:
    limit = days if days is not None else portfolio.settings_for_tenant().unmatched_leg_days
    cutoff = household_today(current_tenant().time_zone) - dt.timedelta(days=limit)
    return list(
        InvestmentTransaction.objects.filter(
            cash_leg_status="pending_match", trade_date__lte=cutoff
        ).order_by("trade_date")
    )
