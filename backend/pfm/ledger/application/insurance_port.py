"""The ledger's public port for the insurance module (F16 contracts/module-ports.md).

Insurance builds no journal entries itself: it names the entry and the account, and the ledger
reclassifies or posts through its templates. A premium is paid only by a posted entry.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor, owner_actor
from pfm.ledger.application import (
    accounts_port,
    investments_port,
    obligation_port,
    posting,
    queries,
    reclassification,
)
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

RECEIVABLE = "SYS-INSURER-RECEIVABLE"


@dataclass(frozen=True)
class EntryInfo:
    id: uuid.UUID
    entry_date: dt.date
    description: str
    posted: bool
    kind: str
    amount: Decimal  # the total debited


def _info(entry: JournalEntry) -> EntryInfo:
    total = sum(
        (line.amount for line in JournalLine.objects.filter(entry=entry, side="D")), Decimal(0)
    )
    return EntryInfo(
        entry.id,
        entry.entry_date,
        entry.description,
        entry.state == JournalEntry.State.POSTED,
        entry.kind,
        total,
    )


def entry_info(entry_id: uuid.UUID) -> EntryInfo | None:
    entry = JournalEntry.objects.filter(id=entry_id).first()
    return _info(entry) if entry else None


def outgoing_candidates(start: dt.date, end: dt.date) -> list[EntryInfo]:
    """Posted payments out of a household account in a date range, one row per entry."""
    seen: dict[uuid.UUID, EntryInfo] = {}
    for line in obligation_port.outgoing_lines_between(start, end):
        if line.entry_id not in seen:
            seen[line.entry_id] = EntryInfo(
                line.entry_id, line.entry_date, line.description, True, line.entry_kind, Decimal(0)
            )
        info = seen[line.entry_id]
        seen[line.entry_id] = EntryInfo(
            info.id, info.entry_date, info.description, True, info.kind, info.amount + line.amount
        )
    return list(seen.values())


def create_asset_account(name: str, external_ref: uuid.UUID, holders: list[uuid.UUID]) -> uuid.UUID:
    """The ledger asset account behind a savings policy: its balance is the cost (R6)."""
    info = accounts_port.create_backing_account(
        name=name, type="asset", currency="INR", external_ref=external_ref
    )
    accounts_port.set_parties(info.id, holders, [])
    return info.id


def account_balance(account_id: uuid.UUID, as_of: dt.date) -> Decimal:
    return queries.account_balance(repositories.get_account(account_id), as_of).amount


def close_account(account_id: uuid.UUID) -> None:
    accounts_port.close_account(account_id)


def _owner() -> Actor:
    actor = owner_actor()
    if actor is None:
        raise Problem("This household has no owner to act for.")
    return actor


def _line_no(entry_id: uuid.UUID, side: str, account_type: str) -> int | None:
    row = (
        JournalLine.objects.filter(entry_id=entry_id, side=side, ledger_account__type=account_type)
        .order_by("line_no")
        .first()
    )
    return row.line_no if row else None


def reclassify_expense_to_asset(
    entry_id: uuid.UUID, account_id: uuid.UUID, audit: AuditActor
) -> uuid.UUID:
    """A savings premium is a transfer into the policy asset, not spending."""
    entry = JournalEntry.objects.get(id=entry_id)
    line_no = _line_no(entry_id, "D", "expense")
    if line_no is None:
        raise Problem("This payment has no spending line to move into the policy.")
    moved = reclassification.reclassify(
        entry,
        line_no,
        account_id,
        "Savings premium: moved into the policy asset",
        _owner(),
        investments_port.derived_context(audit, "insurance savings premium"),
    )
    return moved.id


def _category(ref: str) -> Category | None:
    return Category.objects.filter(template_ref=ref, active=True).first()


def post_proceeds(
    account_id: uuid.UUID,
    receiving_entry_id: uuid.UUID,
    cost: Decimal,
    proceeds: Decimal,
    audit: AuditActor,
) -> list[uuid.UUID]:
    """Maturity or surrender proceeds: up to the cost back to the policy asset, any excess to
    "Insurance maturity gain", any shortfall to "Surrender charge" (plan Q3)."""
    entry = JournalEntry.objects.get(id=receiving_entry_id)
    line_no = _line_no(receiving_entry_id, "C", "income")
    if line_no is None:
        raise Problem("This receipt has no income line to move into the policy.")
    ctx = investments_port.derived_context(audit, "insurance proceeds")
    to_asset = min(cost, proceeds)
    targets = []
    if to_asset > 0:
        targets.append(reclassification.SplitTarget(account_id, Money(to_asset, "INR")))
    if proceeds > cost:
        gain_account = repositories.system_account("SYS-HOUSEHOLD-INCOME")
        targets.append(
            reclassification.SplitTarget(
                gain_account.id,
                Money(proceeds - cost, "INR"),
                _category("inc.insurance_maturity_gain"),
            )
        )
    ids: list[uuid.UUID] = []
    moved = reclassification.reclassify_split(
        entry,
        line_no,
        targets,
        "Policy proceeds",
        _owner(),
        ctx,
    )
    ids.append(moved.id)
    if cost > proceeds:
        expense = repositories.system_account("SYS-HOUSEHOLD-EXPENSES")
        charge = _category("exp.surrender_charge")
        asset = repositories.get_account(account_id)
        lines = get_template("fee")(
            amount=Money(cost - proceeds, "INR"),
            expense_account=AccountRef(expense.id, expense.currency, expense.type),
            charged_to=AccountRef(asset.id, asset.currency, asset.type),
            category_id=charge.id if charge else None,
        )
        draft = EntryDraft(entry.entry_date, "Surrender charge", JournalEntry.Kind.JOURNAL, lines)
        ids.append(posting.post(draft, ctx).id)
    return ids


def claim_category(ref: str = "exp.health.doctor") -> uuid.UUID | None:
    category = _category(ref)
    return category.id if category else None


def post_claim(
    template: str,
    on: dt.date,
    description: str,
    amount: Decimal,
    audit: AuditActor,
    credit_entry_id: uuid.UUID | None = None,
    category_ref: str = "exp.health.doctor",
) -> uuid.UUID:
    """claim_receivable, claim_settlement or claim_writeback, all through the ledger templates."""
    ctx = investments_port.derived_context(audit, f"insurance {template}")
    receivable = repositories.system_account(RECEIVABLE)
    expense = repositories.system_account("SYS-HOUSEHOLD-EXPENSES")
    money = Money(amount, "INR")
    if template == "claim_receivable":
        return investments_port.post_event(
            template,
            on=on,
            description=description,
            ctx=ctx,
            amount=money,
            receivable=receivable.id,
            expense_account=expense.id,
            category_id=claim_category(category_ref),
        )
    if template == "claim_writeback":
        return investments_port.post_event(
            template,
            on=on,
            description=description,
            ctx=ctx,
            amount=money,
            receivable=receivable.id,
            expense_account=expense.id,
            category_id=claim_category(category_ref),
        )
    credit = LedgerAccount.objects.get(code="SYS-UNCAT-INCOME", is_system=True)
    return investments_port.post_event(
        template,
        on=on,
        description=description,
        ctx=ctx,
        amount=money,
        receivable=receivable.id,
        credit_account=credit.id,
    )
