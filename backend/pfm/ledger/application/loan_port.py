"""What the loans module (F05) needs from the ledger: posting loan events through the named
templates, splitting a bank debit, reading entries and recurring EMI items. Loans never import
ledger models (Principle VII); this is the one door."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, posting, recurring
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.reclassification import SplitTarget, reclassify_split
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, ChargePart, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    ExpectedEntry,
    JournalEntry,
    JournalLine,
)

PENDING = "SYS-LOAN-PURCHASE-PENDING"
EXPENSES = "SYS-HOUSEHOLD-EXPENSES"
INCOME = "SYS-HOUSEHOLD-INCOME"
PAYABLES = "SYS-PAYABLES"
CATEGORY_REFS = {
    "interest": "exp.loan_interest",
    "tax": "exp.loan_charges_tax",
    "processing_fee": "exp.loan_charges.processing_fee",
    "bounce": "exp.loan_charges.bounce",
    "penal_interest": "exp.loan_charges.penal_interest",
    "prepayment": "exp.loan_charges.prepayment",
    "foreclosure": "exp.loan_charges.foreclosure",
    "late_fee": "exp.loan_charges.late_fee",
    "late": "exp.loan_charges.late_fee",
    "other": "exp.loan_charges",
    "private_interest": "inc.interest.private_loans",
}


@dataclass(frozen=True)
class ChargeAmount:
    kind: str  # a key of CATEGORY_REFS, or "tax"
    amount: Decimal


@dataclass(frozen=True)
class EntryInfo:
    id: uuid.UUID
    date: dt.date
    description: str
    state: str
    lines: tuple[tuple[uuid.UUID, str, Decimal], ...]  # (ledger account id, "D"|"C", amount)


@dataclass(frozen=True)
class ExpectedInfo:
    id: uuid.UUID
    occurrence_date: dt.date
    expected_amount: Decimal | None
    state: str  # upcoming | fulfilled | skipped
    fulfilled_entry_id: uuid.UUID | None


def _ref(ledger_id: uuid.UUID) -> AccountRef:
    account = repositories.get_account(ledger_id)
    return AccountRef(account.id, account.currency, account.type)


def _sys(code: str) -> AccountRef:
    account = repositories.system_account(code)
    return AccountRef(account.id, account.currency, account.type)


def category_id(key: str) -> uuid.UUID | None:
    """The household's copy of a starter category, found by its template reference."""
    found: uuid.UUID | None = (
        Category.objects.filter(template_ref=CATEGORY_REFS[key], active=True)
        .values_list("id", flat=True)
        .first()
    )
    return found


def _post(on: dt.date, description: str, lines: tuple, ctx: PostingContext) -> uuid.UUID:  # type: ignore[type-arg]
    entry = posting.post(EntryDraft(on, description, JournalEntry.Kind.TRANSFER, lines), ctx)
    return entry.id


def _charge_parts(charges: Iterable[ChargeAmount], currency: str) -> tuple[ChargePart, ...]:
    expense = _sys(EXPENSES)
    return tuple(
        ChargePart(Money(c.amount, currency), expense, category_id(c.kind), c.kind)
        for c in charges
        if c.amount > 0
    )


def balance(ledger_id: uuid.UUID, as_of: dt.date | None = None) -> Money:
    return accounts_port.balances([ledger_id], as_of)[ledger_id]


def moved_after(ledger_id: uuid.UUID, day: dt.date) -> bool:
    """True when anything posted on the account after `day`."""
    return bool(accounts_port.lines_in_range(ledger_id, day + dt.timedelta(days=1), None))


def post_disbursal_to_account(
    on: dt.date, amount: Money, loan_ledger: uuid.UUID, bank_ledger: uuid.UUID, ctx: PostingContext
) -> uuid.UUID:
    lines = get_template("loan_disbursal_to_account")(
        amount=amount, bank=_ref(bank_ledger), loan=_ref(loan_ledger)
    )
    return _post(on, "Loan disbursal", lines, ctx)


def post_disbursal_to_party(
    on: dt.date, amount: Money, loan_ledger: uuid.UUID, ctx: PostingContext
) -> uuid.UUID:
    lines = get_template("loan_disbursal_to_party")(
        amount=amount, pending=_sys(PENDING), loan=_ref(loan_ledger)
    )
    return _post(on, "Loan paid to the seller", lines, ctx)


def post_refinance(
    on: dt.date,
    *,
    cleared: Money,
    topup: Money | None,
    fees: Money | None,
    old_loan_ledger: uuid.UUID,
    new_loan_ledger: uuid.UUID,
    bank_ledger: uuid.UUID | None,
    ctx: PostingContext,
) -> uuid.UUID:
    lines = get_template("loan_disbursal_refinance")(
        cleared=cleared,
        topup=topup,
        fees=fees,
        old_loan=_ref(old_loan_ledger),
        new_loan=_ref(new_loan_ledger),
        bank=_ref(bank_ledger) if bank_ledger else None,
        fee_account=_sys(EXPENSES),
        fee_category_id=category_id("processing_fee"),
    )
    return _post(on, "Refinance: new loan clears the old one", lines, ctx)


def post_payment(
    on: dt.date,
    *,
    principal: Decimal,
    interest: Decimal,
    charges: list[ChargeAmount],
    loan_ledger: uuid.UUID,
    from_ledger: uuid.UUID | None,
    currency: str,
    ctx: PostingContext,
    untracked_payer: bool = False,
    payer_person_id: uuid.UUID | None = None,
    description: str = "Loan payment",
) -> uuid.UUID:
    """A payment posted directly with its split (principal never touches an expense)."""
    parts = _charge_parts(charges, currency)
    untracked = _sys(PAYABLES) if untracked_payer else None
    from_ref = _ref(from_ledger) if from_ledger else untracked
    if from_ref is None:
        raise Problem("Choose the account the payment came from.")
    lines = get_template("loan_payment")(
        principal=Money(principal, currency),
        interest=Money(interest, currency),
        from_account=from_ref,
        loan=_ref(loan_ledger),
        interest_account=_sys(EXPENSES),
        interest_category_id=category_id("interest"),
        charges=parts,
        untracked_payer=untracked,
    )
    if untracked_payer and payer_person_id is not None:
        from dataclasses import replace

        lines = tuple(
            replace(line, counterparty_person_id=payer_person_id)
            if line.account_id == untracked.id  # type: ignore[union-attr]
            else line
            for line in lines
        )
    return _post(on, description, lines, ctx)


def post_receivable_advance(
    on: dt.date,
    amount: Money,
    receivable_ledger: uuid.UUID,
    bank_ledger: uuid.UUID,
    ctx: PostingContext,
) -> uuid.UUID:
    lines = get_template("loan_receivable_advance")(
        amount=amount, receivable=_ref(receivable_ledger), bank=_ref(bank_ledger)
    )
    return _post(on, "Money lent", lines, ctx)


def post_receivable_repayment(
    on: dt.date,
    *,
    principal: Decimal,
    interest: Decimal,
    currency: str,
    receivable_ledger: uuid.UUID,
    bank_ledger: uuid.UUID,
    ctx: PostingContext,
) -> uuid.UUID:
    lines = get_template("loan_receivable_repayment")(
        principal=Money(principal, currency),
        interest=Money(interest, currency),
        bank=_ref(bank_ledger),
        receivable=_ref(receivable_ledger),
        income_account=_sys(INCOME),
        income_category_id=category_id("private_interest"),
    )
    return _post(on, "Repayment received", lines, ctx)


def post_capitalised_interest(
    on: dt.date, amount: Money, loan_ledger: uuid.UUID, ctx: PostingContext
) -> uuid.UUID:
    lines = get_template("loan_capitalised_interest")(
        amount=amount,
        interest_account=_sys(EXPENSES),
        loan=_ref(loan_ledger),
        category_id=category_id("interest"),
    )
    return _post(on, "Interest added to the loan", lines, ctx)


def entry_info(entry_id: uuid.UUID) -> EntryInfo:
    entry = JournalEntry.objects.filter(id=entry_id).first()
    if entry is None:
        raise NotVisible("No such entry.")
    lines = tuple(
        (row.ledger_account_id, row.side, Decimal(row.amount))
        for row in JournalLine.objects.filter(entry=entry).order_by("line_no")
    )
    return EntryInfo(entry.id, entry.entry_date, entry.description, entry.state, lines)


def split_bank_debit(
    actor: Actor,
    ctx: PostingContext,
    entry_id: uuid.UUID,
    *,
    bank_ledger: uuid.UUID | None,
    principal: Decimal,
    interest: Decimal,
    charges: list[ChargeAmount],
    loan_ledger: uuid.UUID,
    currency: str,
    reason: str,
) -> uuid.UUID:
    """Move the debit line of an existing payment entry into principal (the loan account),
    interest and charges, in one atomic Derived entry linked to the original (R4)."""
    entry = JournalEntry.objects.filter(id=entry_id).first()
    if entry is None:
        raise NotVisible("No such entry.")
    debit = [
        row
        for row in JournalLine.objects.filter(entry=entry, side="D").order_by("line_no")
        if row.ledger_account_id != bank_ledger
    ]
    total = principal + interest + sum((c.amount for c in charges), start=Decimal(0))
    match = [row for row in debit if Decimal(row.amount) == total]
    if len(match) != 1:
        raise Problem("The entry doesn't have one debit line that equals the payment.")
    expense = repositories.system_account(EXPENSES)
    targets: list[SplitTarget] = []
    if principal > 0:
        targets.append(SplitTarget(loan_ledger, Money(principal, currency), None))
    if interest > 0:
        targets.append(SplitTarget(expense.id, Money(interest, currency), _category("interest")))
    for charge in charges:
        if charge.amount > 0:
            targets.append(
                SplitTarget(expense.id, Money(charge.amount, currency), _category(charge.kind))
            )
    new_entry = reclassify_split(entry, match[0].line_no, targets, reason, actor, ctx)
    return new_entry.id


def _category(key: str) -> Category | None:
    return Category.objects.filter(template_ref=CATEGORY_REFS[key], active=True).first()


# ------------------------------------------------------------------ recurring EMI items
def create_emi_item(
    actor: Actor,
    audit: AuditActor,
    *,
    name: str,
    currency: str,
    amount: Decimal | None,
    from_ledger: uuid.UUID,
    to_ledger: uuid.UUID,
    start_date: dt.date,
    anchor_day: int,
    end_date: dt.date | None = None,
) -> uuid.UUID:
    item = recurring.create(
        recurring.RecurringRequest(
            name=name,
            kind="transfer",
            currency=currency,
            frequency="monthly",
            start_date=start_date,
            amount=Money(amount, currency) if amount is not None else None,
            from_account_id=from_ledger,
            to_account_id=to_ledger,
            anchor_day=anchor_day,
            end_date=end_date,
        ),
        actor,
        audit,
    )
    return item.id


def change_emi_item(
    actor: Actor,
    audit: AuditActor,
    item_id: uuid.UUID,
    *,
    amount: Decimal | None,
    end_date: dt.date | None,
) -> None:
    item = recurring.get_item(actor, item_id)
    changes: dict[str, object] = {
        "amount": Money(amount, item.currency) if amount is not None else None
    }
    if end_date is not None:
        changes["end_date"] = end_date
    recurring.change(item, changes, actor, audit)


def end_emi_item(actor: Actor, audit: AuditActor, item_id: uuid.UUID) -> None:
    recurring.end(recurring.get_item(actor, item_id), actor, audit)


def expected_for_item(item_id: uuid.UUID) -> list[ExpectedInfo]:
    return [
        ExpectedInfo(
            e.id,
            e.occurrence_date,
            Decimal(e.expected_amount) if e.expected_amount is not None else None,
            e.state,
            e.fulfilled_entry_id,
        )
        for e in ExpectedEntry.objects.filter(recurring_item_id=item_id).order_by("occurrence_date")
    ]


def confirm_expected(
    actor: Actor, audit: AuditActor, expected_id: uuid.UUID, entry_id: uuid.UUID
) -> None:
    entry = JournalEntry.objects.filter(id=entry_id).first()
    if entry is None:
        raise NotVisible("No such entry.")
    recurring.confirm(expected_id, entry, actor, audit)


def post_split_correction(
    on: dt.date,
    description: str,
    moves: list[tuple[uuid.UUID, Decimal, str | None]],
    original_entry_id: uuid.UUID,
    currency: str,
    actor: Actor,
    ctx: PostingContext,
) -> uuid.UUID:
    """Move amounts between the accounts a payment was split into (principal, interest, charges),
    in one Derived entry linked to the payment. `moves` are (ledger account, signed change,
    category key); the changes must add up to zero. A positive change debits the account."""
    from pfm.ledger.application import categories
    from pfm.ledger.domain.entries import Line, Side
    from pfm.ledger.infrastructure.models import CategoryTag, EntryLink, EntryStatus

    if sum((m[1] for m in moves), start=Decimal(0)) != 0:
        raise Problem("The changes must add up to nothing: money only moves between parts.")
    live = [m for m in moves if m[1] != 0]
    if not live:
        raise Problem("Nothing changes in this split.")
    lines = tuple(
        Line(
            ledger_id,
            Side.DEBIT if delta > 0 else Side.CREDIT,
            Money(abs(delta), currency),
            _ref(ledger_id).currency,
        )
        for ledger_id, delta, _ in live
    )
    derived = PostingContext(
        actor=ctx.actor,
        source_type=ctx.source_type,
        status=EntryStatus.Status.DERIVED,
        status_reason=f"split corrected on {original_entry_id}",
        relocate_locked=True,
        source_ref_extra=ctx.source_ref_extra,
    )
    entry = posting.post(
        EntryDraft(on, description, JournalEntry.Kind.RECLASSIFICATION, lines), derived
    )
    for index, (_, _, key) in enumerate(live):
        if key is None:
            continue
        category = _category(key)
        assert category is not None
        row = JournalLine.objects.select_related("ledger_account").get(
            entry=entry, line_no=index + 1
        )
        categories.tag_line(row, category, source=CategoryTag.Source.OWNER, actor=ctx.actor)
    original = JournalEntry.objects.get(id=original_entry_id)
    EntryLink.objects.create(
        from_entry=entry,
        to_entry=original,
        link_type=EntryLink.LinkType.RECLASSIFIES,
        created_by=ctx.actor.actor_id,
    )
    del actor
    return entry.id


def expense_ledger_id() -> uuid.UUID:
    return repositories.system_account(EXPENSES).id


def income_ledger_id() -> uuid.UUID:
    return repositories.system_account(INCOME).id
