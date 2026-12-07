"""The ledger's public port for the property module (F22 research R2 and R5).

Properties builds no journal entries itself: it names the event and the property, and the ledger
reclassifies a posted credit or posts through its templates, tagging each line with the property.
Rent is income only when a posted credit is matched to it; a surplus is a liability until its month
arrives.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor, owner_actor
from pfm.ledger.application import accounts_port, categories, corrections, posting, reclassification
from pfm.ledger.domain.entries import EntryDraft, Line
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    JournalEntry,
    JournalLine,
    LinePropertyTag,
)

RENT = "inc.rent"
LATE_FEE = "inc.property.late_fee"
RECOVERIES = "exp.property.recoveries"
LOAN_INTEREST = "exp.loan_interest"
ADVANCE = "SYS-RENT-ADVANCE"
DEPOSITS = "SYS-DEPOSITS-HELD"
INCOME = "SYS-HOUSEHOLD-INCOME"
EXPENSES = "SYS-HOUSEHOLD-EXPENSES"
RECEIVABLES = "SYS-RECEIVABLES"


@dataclass(frozen=True)
class CreditInfo:
    entry_id: uuid.UUID
    line_id: uuid.UUID
    account_id: uuid.UUID
    amount: Decimal
    currency: str
    narration: str
    on: dt.date


@dataclass(frozen=True)
class TaggedLine:
    entry_id: uuid.UUID
    kind: str  # income | expense | recovery
    category: str
    amount: Decimal  # signed: negative when it reduces the figure
    on: dt.date
    unit_id: uuid.UUID | None


def _owner() -> Actor:
    actor = owner_actor()
    if actor is None:
        raise Problem("This household has no owner to act for.")
    return actor


def _category(ref: str) -> Category | None:
    return Category.objects.filter(template_ref=ref, active=True).first()


def _ref(code: str) -> AccountRef:
    row = repositories.system_account(code)
    return AccountRef(row.id, row.currency, row.type)


def _tag(
    line: JournalLine,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    tenancy_id: uuid.UUID | None,
) -> None:
    LinePropertyTag.objects.get_or_create(
        line=line,
        defaults={"property_id": property_id, "unit_id": unit_id, "tenancy_id": tenancy_id},
    )


def _tag_entry(
    entry: JournalEntry,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    tenancy_id: uuid.UUID | None,
    skip_first: bool = False,
) -> None:
    """Tag the lines of a derived entry. The first line reverses the credit's old account and
    belongs to no property."""
    for line in JournalLine.objects.filter(entry=entry).order_by("line_no"):
        if skip_first and line.line_no == 1:
            continue
        _tag(line, property_id, unit_id, tenancy_id)


def credit_info(entry_id: uuid.UUID) -> CreditInfo | None:
    """A posted credit to a household account: where the money landed and how much."""
    entry = JournalEntry.objects.filter(id=entry_id, state=JournalEntry.State.POSTED).first()
    if entry is None:
        return None
    lines = list(JournalLine.objects.filter(entry=entry).select_related("ledger_account"))
    income = next((x for x in lines if x.side == "C" and x.ledger_account.type == "income"), None)
    money = next(
        (
            x
            for x in lines
            if x.side == "D"
            and x.ledger_account.type in ("asset", "liability")
            and not x.ledger_account.is_system
        ),
        None,
    )
    if income is None or money is None:
        return None
    return CreditInfo(
        entry.id, income.id, money.ledger_account_id, income.amount, income.currency,
        entry.description, entry.entry_date,
    )  # fmt: skip


@transaction.atomic
def reclassify_credit(
    entry_id: uuid.UUID,
    template: str,
    property_id: uuid.UUID,
    unit_id: uuid.UUID,
    tenancy_id: uuid.UUID,
    parts: list[tuple[str, Decimal]],
    audit: AuditActor,
) -> uuid.UUID:
    """Move a posted credit's income line to rent income and rent received in advance."""
    if template != "rent_receipt":
        raise Problem(f"The property port cannot reclassify through {template!r}.")
    entry = JournalEntry.objects.get(id=entry_id)
    line = (
        JournalLine.objects.filter(entry=entry, side="C", ledger_account__type="income")
        .order_by("line_no")
        .first()
    )
    if line is None:
        raise Problem("This payment has no income line to move into rent.")
    targets: list[reclassification.SplitTarget] = []
    for kind, amount in parts:
        money = Money(amount, line.currency)
        if kind == "rent_receipt":
            targets.append(
                reclassification.SplitTarget(
                    repositories.system_account(INCOME).id, money, _category(RENT)
                )
            )
        elif kind == "advance_rent_received":
            targets.append(
                reclassification.SplitTarget(repositories.system_account(ADVANCE).id, money)
            )
        else:
            raise Problem(f"Unknown rent part {kind!r}.")
    ctx = accounts_port.derived_context(audit, "rent matched to a tenancy")
    moved = reclassification.reclassify_split(
        entry, line.line_no, targets, "Matched to rent", _owner(), ctx
    )
    _tag_entry(moved, property_id, unit_id, tenancy_id, skip_first=True)
    return moved.id


@transaction.atomic
def reverse_reclassification(entry_id: uuid.UUID, audit: AuditActor) -> None:
    """Undo a match: reverse every entry that moved this credit, keeping their property tags so
    the reversal nets the figures out."""
    ctx = accounts_port.derived_context(audit, "rent match reversed")
    moved = JournalEntry.objects.filter(
        links_out__to_entry_id=entry_id, links_out__link_type=EntryLink.LinkType.RECLASSIFIES
    )
    for entry in moved:
        tags = {
            t.line.line_no: t
            for t in LinePropertyTag.objects.filter(line__entry=entry).select_related("line")
        }
        result = corrections.correct(entry, "Match reversed", None, _owner(), ctx)
        for line in JournalLine.objects.filter(entry=result.reversal):
            source = tags.get(line.line_no)
            if source is not None:
                _tag(line, source.property_id, source.unit_id, source.tenancy_id)


def _post(
    on: dt.date, description: str, lines: tuple[Line, ...], audit: AuditActor, reason: str
) -> JournalEntry:
    """Post the draft and give each line the category the template named for it."""
    ctx = accounts_port.derived_context(audit, reason)
    entry = posting.post(EntryDraft(on, description, JournalEntry.Kind.JOURNAL, lines), ctx)
    rows = JournalLine.objects.filter(entry=entry).order_by("line_no")
    for row, line in zip(rows, lines, strict=True):
        if line.category_id is not None:
            categories.tag_line(
                row,
                categories.get_category(line.category_id),
                source=CategoryTag.Source.OWNER,
                actor=audit,
            )
    return entry


def release_advance_rent(
    tenancy_id: uuid.UUID,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    amount: Decimal,
    on: dt.date,
    audit: AuditActor,
) -> uuid.UUID:
    income = repositories.system_account(INCOME)
    rent = _category(RENT)
    lines = get_template("advance_rent_release")(
        amount=Money(amount, income.currency),
        advance_account=_ref(ADVANCE),
        income_account=AccountRef(income.id, income.currency, income.type),
        category_id=rent.id if rent else None,
        memo="Rent paid in advance, now due",
    )
    entry = _post(on, "Advance rent released", lines, audit, "advance rent released")
    _tag_entry(entry, property_id, unit_id, tenancy_id)
    return entry.id


def post_deposit_received(
    entry_id: uuid.UUID,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    tenancy_id: uuid.UUID,
    audit: AuditActor,
) -> uuid.UUID:
    """A deposit arrived as a posted credit: move it out of income into Security deposits held."""
    entry = JournalEntry.objects.get(id=entry_id)
    line = (
        JournalLine.objects.filter(entry=entry, side="C", ledger_account__type="income")
        .order_by("line_no")
        .first()
    )
    if line is None:
        raise Problem("This payment has no income line to move into the deposit.")
    ctx = accounts_port.derived_context(audit, "security deposit received")
    moved = reclassification.reclassify(
        entry, line.line_no, repositories.system_account(DEPOSITS).id,
        "Security deposit received", _owner(), ctx,
    )  # fmt: skip
    _tag_entry(moved, property_id, unit_id, tenancy_id, skip_first=True)
    return moved.id


def post_deposit_settlement(
    tenancy_id: uuid.UUID,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    on: dt.date,
    currency: str,
    cost: Decimal,
    arrears: Decimal,
    recharge: Decimal,
    refund: Decimal,
    shortfall: Decimal,
    refund_account_id: uuid.UUID | None,
    audit: AuditActor,
) -> uuid.UUID:
    income = repositories.system_account(INCOME)
    expense = repositories.system_account(EXPENSES)
    refund_from = None
    if refund_account_id is not None:
        account = repositories.get_account(refund_account_id)
        refund_from = AccountRef(account.id, account.currency, account.type)
    rent, recovery = _category(RENT), _category(RECOVERIES)
    lines = get_template("deposit_settlement")(
        held=_ref(DEPOSITS),
        receivable=_ref(RECEIVABLES),
        income_account=AccountRef(income.id, income.currency, income.type),
        expense_account=AccountRef(expense.id, expense.currency, expense.type),
        currency=currency,
        cost=cost, arrears=arrears, recharge=recharge, refund=refund, shortfall=shortfall,
        refund_from=refund_from,
        rent_category_id=rent.id if rent else None,
        recovery_category_id=recovery.id if recovery else None,
    )  # fmt: skip
    entry = _post(on, "Deposit settled at move-out", lines, audit, "deposit settled")
    _tag_entry(entry, property_id, unit_id, tenancy_id)
    return entry.id


def tag_entry(
    entry_id: uuid.UUID,
    property_id: uuid.UUID,
    unit_id: uuid.UUID | None,
) -> int:
    """Tag the categorised income and expense lines of an owner entry with a property, so its
    cost or income appears in that property's P&L."""
    entry = JournalEntry.objects.get(id=entry_id)
    count = 0
    for line in JournalLine.objects.filter(
        entry=entry, ledger_account__type__in=("income", "expense")
    ):
        if categories.current_tags([line.id]).get(line.id) is not None:
            _tag(line, property_id, unit_id, None)
            count += 1
    return count


def property_lines(property_id: uuid.UUID, start: dt.date, end: dt.date) -> list[TaggedLine]:
    """Categorised tagged lines in a period, signed so that a reversal nets the figure out."""
    tags = LinePropertyTag.objects.filter(
        property_id=property_id, line__entry__entry_date__range=(start, end)
    ).select_related("line__entry", "line__ledger_account")
    current = categories.current_tags([t.line_id for t in tags])
    out: list[TaggedLine] = []
    for t in tags:
        category = current.get(t.line_id)
        if category is None:
            continue
        line = t.line
        credit = line.side == "C"
        if category.category.template_ref == LOAN_INTEREST:
            continue  # interest sits below net operating income; see `loan_interest`
        if category.category.kind == "income":
            kind, signed = "income", line.amount if credit else -line.amount
        elif category.category.template_ref == RECOVERIES:
            kind, signed = "recovery", line.amount if credit else -line.amount
        else:
            kind, signed = "expense", -line.amount if credit else line.amount
        out.append(
            TaggedLine(
                line.entry_id, kind, category.category.name, signed, line.entry.entry_date,
                t.unit_id,
            )
        )  # fmt: skip
    return out


def loan_interest(property_id: uuid.UUID, start: dt.date, end: dt.date) -> Decimal:
    """Interest on loans for this property: tagged lines in the loan interest category."""
    tags = LinePropertyTag.objects.filter(
        property_id=property_id, line__entry__entry_date__range=(start, end)
    ).select_related("line")
    current = categories.current_tags([t.line_id for t in tags])
    total = Decimal(0)
    for t in tags:
        tag = current.get(t.line_id)
        if tag is not None and tag.category.template_ref == LOAN_INTEREST:
            total += t.line.amount if t.line.side == "D" else -t.line.amount
    return total
