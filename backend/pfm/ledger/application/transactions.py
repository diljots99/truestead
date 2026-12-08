"""TransactionService: plain-language events turned into balanced entries (FR-005, T045).

US1 covers income and expense. US3 adds transfer, card payment and loan payment (FR-018 to
FR-020); split arrives with US4.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, replace
from decimal import Decimal

from django.db import transaction

from pfm.common import memo
from pfm.common.money import Money, MoneyError
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application import membership as people
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, categories, posting
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.allocator import allocate
from pfm.ledger.domain.entries import EntryDraft, Line
from pfm.ledger.domain.templates import AccountRef, SplitPartSpec, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

SUPPORTED = {"income", "expense", "transfer", "card_payment", "loan_payment", "split"}
TRANSFER_KINDS = {"transfer", "card_payment", "loan_payment"}


class UnsupportedKind(Problem):
    code = "unsupported_kind"
    title = "This kind of transaction isn't available yet"


class WrongAccount(Problem):
    code = "wrong_account"
    title = "That account can't be used here"


class UnallocatedAmount(Problem):
    code = "unallocated_amount"
    title = "The parts don't add up to the total"


@dataclass(frozen=True)
class SplitPart:
    amount: Money
    category_id: uuid.UUID | None = None
    owed_by_person_id: uuid.UUID | None = None
    memo: str = ""


@dataclass(frozen=True)
class TransactionRequest:
    kind: str
    date: dt.date
    description: str
    amount: Money
    from_account_id: uuid.UUID | None = None
    to_account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    post: bool = True
    interest_amount: Money | None = None
    parts: tuple[SplitPart, ...] = ()
    original_amount: Money | None = None  # foreign-currency spend, kept as reference (FR-039)
    reference: str | None = None  # a payment reference the owner typed (UTR, cheque number, ...)


def _account(actor: Actor, account_id: uuid.UUID | None, role: str) -> LedgerAccount:
    if account_id is None:
        raise WrongAccount(f"Choose the account the money {role}.")
    account: LedgerAccount | None = memo.remember(
        ("ledger_account", current_tenant_id(), account_id),
        lambda: LedgerAccount.objects.filter(id=account_id).first(),
    )
    if account is None or not can_use(actor, account.id, account.is_system):
        raise NotVisible("No such account.")
    if account.state != LedgerAccount.State.ACTIVE:
        raise WrongAccount(f"{account.name} is closed. Reopen it or choose another account.")
    return account


def _optional(
    actor: Actor, account_id: uuid.UUID | None, default_code: str, role: str
) -> LedgerAccount:
    if account_id is None:
        return repositories.system_account(default_code)
    return _account(actor, account_id, role)


def ref(account: LedgerAccount) -> AccountRef:
    return AccountRef(account.id, account.currency, account.type)


def _split_lines(
    request: TransactionRequest, actor: Actor
) -> tuple[tuple[Line, ...], list[Category | None]]:
    """Lines for a split, plus each part's category (None for receivable parts)."""
    receipt = request.to_account_id is not None and request.from_account_id is None
    if (request.from_account_id is None) == (request.to_account_id is None):
        raise WrongAccount(
            "Choose the one account the whole amount was paid from or received into."
        )
    money_account = _account(
        actor,
        request.to_account_id if receipt else request.from_account_id,
        "arrived in" if receipt else "left from",
    )
    try:
        placed = sum((p.amount for p in request.parts), Money.zero(request.amount.currency))
        remaining = request.amount - placed
    except MoneyError as exc:
        raise WrongAccount("Every part must use the same currency as the total.") from exc
    if not remaining.is_zero():
        raise UnallocatedAmount(
            f"{remaining.display()} of {request.amount.display()} is not placed in a part yet."
            if remaining.is_positive()
            else f"The parts add up to {(-remaining).display()} more than the total.",
            unallocated=remaining.as_string(),
        )
    category_account = repositories.system_account(
        "SYS-HOUSEHOLD-INCOME" if receipt else "SYS-HOUSEHOLD-EXPENSES"
    )
    chosen: list[Category | None] = []
    specs = []
    for no, part in enumerate(request.parts, start=1):
        category = categories.get_category(part.category_id) if part.category_id else None
        if part.owed_by_person_id is not None:
            if category is not None:
                raise WrongAccount(f"Part {no} is owed back, so it has no category.")
            if people.active_person_name(part.owed_by_person_id) is None:
                raise NotVisible(f"Part {no}: no such person.")
        elif category is not None:
            categories.check_fits(category, category_account.type)
        chosen.append(category)
        specs.append(
            SplitPartSpec(part.amount, part.category_id, part.owed_by_person_id, part.memo)
        )
    try:
        lines = get_template("split")(
            total=request.amount,
            money_account=ref(money_account),
            parts=tuple(specs),
            category_account=ref(category_account),
            receivable_account=ref(repositories.system_account("SYS-RECEIVABLES")),
            receipt=receipt,
        )
    except ValueError as exc:
        raise WrongAccount(str(exc)) from exc
    return lines, chosen


def _transfer_lines(
    request: TransactionRequest, actor: Actor, category: Category | None
) -> tuple[Line, ...]:
    transit = ref(repositories.system_account("SYS-TRANSFER-IN-TRANSIT"))
    sending = (
        ref(_account(actor, request.from_account_id, "left from"))
        if request.from_account_id
        else None
    )
    receiving = (
        ref(_account(actor, request.to_account_id, "arrived in")) if request.to_account_id else None
    )
    try:
        if request.kind == "transfer":
            return get_template("transfer")(
                amount=request.amount,
                from_account=sending,
                to_account=receiving,
                in_transit=transit,
            )
        if sending is None or receiving is None:
            raise WrongAccount("Choose both the account paid from and the account paid to.")
        if request.kind == "card_payment":
            return get_template("card_payment")(
                amount=request.amount, from_account=sending, card=receiving
            )
        interest_account = ref(repositories.system_account("SYS-HOUSEHOLD-EXPENSES"))
        if category is not None:
            categories.check_fits(category, interest_account.type)
        return get_template("loan_payment")(
            principal=request.amount,
            interest=request.interest_amount,
            from_account=sending,
            loan=receiving,
            interest_account=interest_account,
            interest_category_id=category.id if category else None,
        )
    except ValueError as exc:
        raise WrongAccount(str(exc)) from exc


@transaction.atomic
def record(request: TransactionRequest, actor: Actor, ctx: PostingContext) -> JournalEntry:
    """Record income or expense, posted (default) or as a draft, with an optional category."""
    if request.kind not in SUPPORTED:
        raise UnsupportedKind(
            f"Recording a {request.kind.replace('_', ' ')} comes in a later release."
        )
    category = categories.get_category(request.category_id) if request.category_id else None
    split_categories: list[Category | None] = []
    if request.kind == "split":
        lines, split_categories = _split_lines(request, actor)
        entry_kind = "split"
        category_for_tags = None
    elif request.kind in TRANSFER_KINDS:
        lines = _transfer_lines(request, actor, category)
        entry_kind = "transfer"
        category_for_tags = category if request.kind == "loan_payment" else None
    elif request.kind == "expense":
        paid_from = _account(actor, request.from_account_id, "left from")
        expense_account = _optional(
            actor, request.to_account_id, "SYS-HOUSEHOLD-EXPENSES", "was spent on"
        )
        if category is not None:
            categories.check_fits(category, expense_account.type)
        try:
            lines = get_template("expense")(
                amount=request.amount,
                expense_account=ref(expense_account),
                paid_from=ref(paid_from),
                category_id=category.id if category else None,
            )
        except ValueError as exc:
            raise WrongAccount(str(exc)) from exc
    else:
        received_into = _account(actor, request.to_account_id, "arrived in")
        income_account = _optional(
            actor, request.from_account_id, "SYS-HOUSEHOLD-INCOME", "came from"
        )
        if category is not None:
            categories.check_fits(category, income_account.type)
        try:
            lines = get_template("income")(
                amount=request.amount,
                income_account=ref(income_account),
                received_into=ref(received_into),
                category_id=category.id if category else None,
            )
        except ValueError as exc:
            raise WrongAccount(str(exc)) from exc
    if request.kind not in TRANSFER_KINDS and request.kind != "split":
        entry_kind = request.kind
        category_for_tags = category
    if request.original_amount is not None:
        if request.original_amount.currency == request.amount.currency:
            raise WrongAccount("The original amount is for a different currency than the charge.")
        lines = (replace(lines[0], original_amount=request.original_amount), *lines[1:])
    draft = EntryDraft(request.date, request.description, entry_kind, lines)
    entry = posting.post(draft, ctx) if request.post else posting.save_draft(draft, ctx)
    if request.reference and request.reference.strip():
        accounts_port.add_reference(
            entry.id, "other", request.reference, "owner", ctx.actor.actor_id
        )
    if request.kind == "split":
        source = CategoryTag.Source.OWNER if actor.is_owner else CategoryTag.Source.MEMBER
        part_lines = list(
            JournalLine.objects.filter(entry=entry, line_no__lte=len(split_categories))
            .select_related("ledger_account")
            .order_by("line_no")
        )
        for line, part_category in zip(part_lines, split_categories, strict=True):
            if part_category is not None:
                categories.tag_line(line, part_category, source=source, actor=ctx.actor)
        return entry
    category = category_for_tags
    if category is not None:
        source = CategoryTag.Source.OWNER if actor.is_owner else CategoryTag.Source.MEMBER
        for line in JournalLine.objects.filter(entry=entry).select_related("ledger_account"):
            if line.ledger_account.type in categories.CATEGORY_KINDS:
                categories.tag_line(line, category, source=source, actor=ctx.actor)
    return entry


def even_parts(total: Money, count: int) -> tuple[tuple[Money, ...], int | None]:
    """Equal parts that add up exactly; the last part takes any extra paisa (spec edge case)."""
    allocation = allocate(total, [Decimal(1)] * count)
    return allocation.parts, allocation.adjusted_index
