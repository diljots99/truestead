"""The ledger's public port for the accounts module (F02 research R2).

Everything F02 needs from the ledger goes through here: it creates backing accounts, drives who can
see an account, reads balances and posted lines, and records payment references. Nothing in this
module knows about financial-account concepts such as statements or holders' shares.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Case, DecimalField, Exists, F, OuterRef, Q, Sum, Value, When

from pfm.audit.application.services import AuditActor
from pfm.common import memo
from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, corrections, links, posting, reclassification
from pfm.ledger.application import entries as entries_module
from pfm.ledger.application import register as register_module
from pfm.ledger.application.categorisation import settled_entry_ids
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.queries import DEBIT_NORMAL
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    EntryReference,
    EntryStatus,
    JournalEntry,
    JournalLine,
    LedgerAccount,
    LedgerAccountParty,
)

_ZERO = Value(Decimal(0), output_field=DecimalField(max_digits=19, decimal_places=4))


@dataclass(frozen=True)
class PostedLine:
    """A posted journal line, as reconciliation and matching read it."""

    line_id: uuid.UUID
    entry_id: uuid.UUID
    entry_date: dt.date
    entry_kind: str
    description: str
    memo: str
    side: str  # "D" or "C"
    amount: Money
    ledger_account_id: uuid.UUID


@dataclass(frozen=True)
class AccountInfo:
    id: uuid.UUID
    name: str
    type: str
    currency: str
    state: str


def create_backing_account(
    *, name: str, type: str, currency: str, external_ref: uuid.UUID
) -> AccountInfo:
    """Create the ledger account behind a financial account: an asset, or a liability for a card."""
    if type not in (LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY):
        raise Problem("A financial account is backed by an asset or a liability account.")
    account = LedgerAccount.objects.create(
        code=f"FA-{external_ref.hex[:12].upper()}",
        name=name,
        type=type,
        currency=currency,
        external_ref=external_ref,
    )
    return AccountInfo(account.id, account.name, account.type, account.currency, account.state)


def get_account(ledger_account_id: uuid.UUID) -> AccountInfo:
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=ledger_account_id).first()
    if account is None:
        raise NotVisible("No such ledger account.")
    return AccountInfo(account.id, account.name, account.type, account.currency, account.state)


def rename_account(ledger_account_id: uuid.UUID, name: str) -> None:
    LedgerAccount.objects.filter(id=ledger_account_id).update(name=name)


@transaction.atomic
def set_parties(
    ledger_account_id: uuid.UUID,
    holders: Iterable[uuid.UUID],
    responsible: Iterable[uuid.UUID],
) -> None:
    """Replace who is linked to an account. This drives which members can see it (FR-040a).

    A person who is both a holder and responsible gets one link, marked as a holder.
    """
    holder_ids = set(holders)
    responsible_ids = set(responsible) - holder_ids
    LedgerAccountParty.objects.filter(ledger_account_id=ledger_account_id).delete()
    LedgerAccountParty.objects.bulk_create(
        [
            LedgerAccountParty(
                ledger_account_id=ledger_account_id,
                person_id=person,
                relation=LedgerAccountParty.Relation.HOLDER,
                tenant_id=_tenant(),
            )
            for person in sorted(holder_ids, key=str)
        ]
        + [
            LedgerAccountParty(
                ledger_account_id=ledger_account_id,
                person_id=person,
                relation=LedgerAccountParty.Relation.RESPONSIBLE,
                tenant_id=_tenant(),
            )
            for person in sorted(responsible_ids, key=str)
        ]
    )


def _tenant() -> uuid.UUID:
    from pfm.common.tenancy import current_tenant_id

    return current_tenant_id()


def balances(
    ledger_account_ids: Sequence[uuid.UUID], as_of: dt.date | None
) -> dict[uuid.UUID, Money]:
    ids = tuple(ledger_account_ids)
    # inside a `read_scope()` a repeated question is answered from memory (a copy, to be safe)
    return dict(memo.cached(("balances", ids, as_of), lambda: _balances(ids, as_of)))


def _balances(
    ledger_account_ids: Sequence[uuid.UUID], as_of: dt.date | None
) -> dict[uuid.UUID, Money]:
    """Balance of each account in its natural direction, in one grouped query.

    An account with no posted lines has a zero balance; whether that means "Unknown" is the
    accounts module's decision (the opening balance may not be known).
    """
    accounts = {a.id: a for a in LedgerAccount.objects.filter(id__in=list(ledger_account_ids))}
    lines = JournalLine.objects.filter(
        ledger_account_id__in=list(accounts), entry__state=JournalEntry.State.POSTED
    )
    if as_of is not None:
        lines = lines.filter(entry__entry_date__lte=as_of)
    totals = {
        row["ledger_account_id"]: row
        for row in lines.values("ledger_account_id").annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
    }
    result: dict[uuid.UUID, Money] = {}
    for account_id, account in accounts.items():
        row = totals.get(account_id)
        debits, credits = (row["d"], row["c"]) if row else (Decimal(0), Decimal(0))
        signed = debits - credits if account.type in DEBIT_NORMAL else credits - debits
        result[account_id] = Money(signed, account.currency)
    return result


def balance_series(ledger_account_id: uuid.UUID, days: Sequence[dt.date]) -> dict[dt.date, Money]:
    """The balance of one account at the end of each of `days`, from one grouped query.

    Equal to `balances([id], day)` for each day (posted lines only, natural direction), without
    a query per day: the lines are summed per entry date once and accumulated.
    """
    account = LedgerAccount.objects.get(id=ledger_account_id)
    per_date = (
        JournalLine.objects.filter(
            ledger_account_id=ledger_account_id,
            entry__state=JournalEntry.State.POSTED,
            entry__entry_date__lte=max(days),
        )
        .values("entry__entry_date")
        .annotate(
            d=Sum(Case(When(side="D", then=F("amount")), default=_ZERO)),
            c=Sum(Case(When(side="C", then=F("amount")), default=_ZERO)),
        )
        .order_by("entry__entry_date")
    )
    rows = [(r["entry__entry_date"], r["d"], r["c"]) for r in per_date]
    result: dict[dt.date, Money] = {}
    for day in days:
        debits = sum((d for when, d, _ in rows if when <= day), Decimal(0))
        credits = sum((c for when, _, c in rows if when <= day), Decimal(0))
        signed = debits - credits if account.type in DEBIT_NORMAL else credits - debits
        result[day] = Money(signed, account.currency)
    return result


def lines_in_range(
    ledger_account_id: uuid.UUID, start: dt.date | None, end: dt.date | None
) -> list[PostedLine]:
    """Posted lines on an account between two dates (inclusive), oldest first."""
    qs = JournalLine.objects.filter(
        ledger_account_id=ledger_account_id, entry__state=JournalEntry.State.POSTED
    ).select_related("entry")
    if start is not None:
        qs = qs.filter(entry__entry_date__gte=start)
    if end is not None:
        qs = qs.filter(entry__entry_date__lte=end)
    return [
        PostedLine(
            line_id=row.id,
            entry_id=row.entry_id,
            entry_date=row.entry.entry_date,
            entry_kind=row.entry.kind,
            description=row.entry.description,
            memo=row.memo,
            side=row.side,
            amount=Money(row.amount, row.currency),
            ledger_account_id=row.ledger_account_id,
        )
        for row in qs.order_by("entry__entry_date", "entry_id", "line_no")
    ]


def close_account(ledger_account_id: uuid.UUID) -> None:
    """Stop postings to the account (F01 refuses a closed account). The history stays."""
    updated = LedgerAccount.objects.filter(id=ledger_account_id).update(
        state=LedgerAccount.State.CLOSED
    )
    if not updated:
        raise NotVisible("No such ledger account.")


def reopen_account(ledger_account_id: uuid.UUID) -> None:
    updated = LedgerAccount.objects.filter(id=ledger_account_id).update(
        state=LedgerAccount.State.ACTIVE
    )
    if not updated:
        raise NotVisible("No such ledger account.")


def add_reference(
    entry_id: uuid.UUID, kind: str, value: str, source: str, created_by: str
) -> EntryReference:
    """Record a payment reference on an entry. The value is stored normalised (upper case, no
    separators), so equal references compare equal however they were typed."""
    if kind not in EntryReference.Kind.values or source not in EntryReference.Source.values:
        raise Problem("Unknown reference kind or source.")
    normal = "".join(ch for ch in value.upper() if ch.isalnum())
    if not normal:
        raise Problem("A reference needs letters or digits.")
    if not JournalEntry.objects.filter(id=entry_id).exists():
        raise NotVisible("No such entry.")
    existing: EntryReference | None = EntryReference.objects.filter(
        entry_id=entry_id, kind=kind, value=normal
    ).first()
    if existing is not None:
        return existing
    reference: EntryReference = EntryReference.objects.create(
        entry_id=entry_id, kind=kind, value=normal, source=source, created_by=created_by
    )
    return reference


def add_references(
    items: Iterable[tuple[uuid.UUID, str, str]], source: str, created_by: str
) -> int:
    """`add_reference` for many (entry id, kind, value) rows of entries that exist, with one query
    to find what is already there and one insert for the rest. Returns how many were added."""
    if source not in EntryReference.Source.values:
        raise Problem("Unknown reference kind or source.")
    wanted: dict[tuple[uuid.UUID, str, str], None] = {}
    for entry_id, kind, value in items:
        normal = "".join(ch for ch in value.upper() if ch.isalnum())
        if kind not in EntryReference.Kind.values:
            raise Problem("Unknown reference kind or source.")
        if not normal:
            raise Problem("A reference needs letters or digits.")
        wanted[(entry_id, kind, normal)] = None
    if not wanted:
        return 0
    have = set(
        EntryReference.objects.filter(entry_id__in={k[0] for k in wanted}).values_list(
            "entry_id", "kind", "value"
        )
    )
    fresh = [k for k in wanted if k not in have]
    EntryReference.objects.bulk_create(
        [
            EntryReference(
                tenant_id=current_tenant_id(),
                entry_id=entry_id,
                kind=kind,
                value=value,
                source=source,
                created_by=created_by,
            )
            for entry_id, kind, value in fresh
        ]
    )
    return len(fresh)


def references_for(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[tuple[str, str]]]:
    """(kind, value) references per entry."""
    found: dict[uuid.UUID, list[tuple[str, str]]] = {}
    for row in EntryReference.objects.filter(entry_id__in=list(entry_ids)).order_by("created_at"):
        found.setdefault(row.entry_id, []).append((row.kind, row.value))
    return found


def entries_with_reference(value: str) -> list[uuid.UUID]:
    """Entries carrying this (already normalised) reference."""
    return list(
        EntryReference.objects.filter(value=value).values_list("entry_id", flat=True).distinct()
    )


def posted_lines_by_ids(line_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, PostedLine]:
    """Posted lines by id (drafts are left out)."""
    rows = JournalLine.objects.filter(
        id__in=list(line_ids), entry__state=JournalEntry.State.POSTED
    ).select_related("entry")
    return {
        row.id: PostedLine(
            line_id=row.id,
            entry_id=row.entry_id,
            entry_date=row.entry.entry_date,
            entry_kind=row.entry.kind,
            description=row.entry.description,
            memo=row.memo,
            side=row.side,
            amount=Money(row.amount, row.currency),
            ledger_account_id=row.ledger_account_id,
        )
        for row in rows
    }


def mark_verified(
    entry_ids: Iterable[uuid.UUID], reason: str, evidence_ref: dict[str, object], recorded_by: str
) -> int:
    """Add a Verified status to each entry that is not already Verified (history is kept).
    Returns how many entries changed."""
    changed = 0
    for entry in JournalEntry.objects.filter(
        id__in=list(entry_ids), state=JournalEntry.State.POSTED
    ):
        if repositories.current_status(entry.id) == EntryStatus.Status.VERIFIED:
            continue
        repositories.add_status(
            entry,
            EntryStatus.Status.VERIFIED,
            reason,
            recorded_by=recorded_by,
            recorded_at=get_clock().now(),
            evidence_ref=evidence_ref,
        )
        changed += 1
    return changed


# ------------------------------------------------------------------ transfers (F02 US3, R8)

TRANSIT = "SYS-TRANSFER-IN-TRANSIT"


@dataclass(frozen=True)
class TransferCandidate:
    """A posted line on a tracked account that could be one side of an own-account transfer.

    `other_side` says what the entry's other line currently is: `transit` (a one-sided transfer),
    or `income` or `expense` (money recorded as earned or spent). `other_line_no` is that line,
    which linking moves to Transfer in transit when it isn't there already.
    """

    line: PostedLine
    other_side: str
    other_line_no: int

    @property
    def is_outflow(self) -> bool:
        """Credits leave an asset and also add to a liability, so a credit is money going out."""
        return self.line.side == "C"


def _posted_line(row: JournalLine) -> PostedLine:
    return PostedLine(
        line_id=row.id,
        entry_id=row.entry_id,
        entry_date=row.entry.entry_date,
        entry_kind=row.entry.kind,
        description=row.entry.description,
        memo=row.memo,
        side=row.side,
        amount=Money(row.amount, row.currency),
        ledger_account_id=row.ledger_account_id,
    )


def transfer_candidates(
    tracked_ledger_ids: Iterable[uuid.UUID],
    *,
    kinds: Iterable[str] = ("transfer", "income", "expense"),
    line_ids: Iterable[uuid.UUID] | None = None,
) -> list[TransferCandidate]:
    """Unlinked posted lines on tracked accounts that could pair up as an own-account transfer.

    `kinds` and `line_ids` narrow what is read (a list that needs only one-sided transfers, or the
    lines of a few proposals, must not load every expense on the account); each line qualifies on
    its own, so narrowing never changes whether a line is returned.

    An entry qualifies when it has exactly two lines, one on a tracked account and the other on
    Transfer in transit or an income or expense account, was not corrected, and is not linked.
    Reclassifications are followed: an income entry that was moved to transit counts as a
    one-sided transfer again after it is unlinked.
    """
    tracked = set(tracked_ledger_ids)
    qs = JournalLine.objects.filter(
        ledger_account_id__in=tracked,
        entry__state=JournalEntry.State.POSTED,
        entry__kind__in=list(kinds),
    ).select_related("entry")
    if line_ids is not None:
        qs = qs.filter(id__in=list(line_ids))
    rows = list(qs)
    entry_ids = {r.entry_id for r in rows}
    if not entry_ids:
        return []
    entry_ids -= settled_entry_ids(entry_ids)
    linked = _linked_entry_ids(entry_ids)
    entry_ids -= linked
    lines_by_entry: dict[uuid.UUID, list[JournalLine]] = {}
    for row in JournalLine.objects.filter(entry_id__in=entry_ids).select_related("ledger_account"):
        lines_by_entry.setdefault(row.entry_id, []).append(row)
    reclass: dict[uuid.UUID, list[uuid.UUID]] = {}
    for link in EntryLink.objects.filter(
        to_entry_id__in=entry_ids, link_type=EntryLink.LinkType.RECLASSIFIES
    ).order_by("id"):
        reclass.setdefault(link.to_entry_id, []).append(link.from_entry_id)
    reclass_lines: dict[uuid.UUID, list[JournalLine]] = {}
    for row in (
        JournalLine.objects.filter(entry_id__in={r for rs in reclass.values() for r in rs})
        .select_related("ledger_account")
        .order_by("line_no")
    ):
        reclass_lines.setdefault(row.entry_id, []).append(row)
    found: list[TransferCandidate] = []
    for row in sorted(rows, key=lambda r: (r.entry.entry_date, r.entry_id, r.line_no)):
        if row.entry_id not in entry_ids:
            continue
        pair = lines_by_entry[row.entry_id]
        others = [ln for ln in pair if ln.id != row.id]
        if len(pair) != 2 or others[0].ledger_account_id in tracked:
            continue
        other = others[0]
        account = other.ledger_account
        for reclass_id in reclass.get(row.entry_id, []):
            account = reclass_lines[reclass_id][1].ledger_account  # the new side of a move
        side = (
            "transit"
            if account.code == TRANSIT
            else account.type
            if account.type in ("income", "expense")
            else None
        )
        # a one-sided transfer that was classified (a gift, a loan) no longer waits for a partner
        if side is None or (row.entry.kind == "transfer" and side != "transit"):
            continue
        found.append(TransferCandidate(_posted_line(row), side, other.line_no))
    return found


def _linked_entry_ids(entry_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    rows = (
        EntryLink.objects.filter(
            Q(from_entry_id__in=entry_ids) | Q(to_entry_id__in=entry_ids),
            link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
            unlinks_link__isnull=True,
        )
        .filter(~Exists(undone))
        .values_list("from_entry_id", "to_entry_id")
    )
    return {e for pair in rows for e in pair}


def lines_of_entries(
    entry_ids: Iterable[uuid.UUID],
) -> dict[tuple[uuid.UUID, uuid.UUID], PostedLine]:
    """The first posted line of each (entry, ledger account), for many entries in one query."""
    found: dict[tuple[uuid.UUID, uuid.UUID], PostedLine] = {}
    rows = (
        JournalLine.objects.filter(
            entry_id__in=list(entry_ids), entry__state=JournalEntry.State.POSTED
        )
        .select_related("entry")
        .order_by("line_no")
    )
    for row in rows:
        found.setdefault((row.entry_id, row.ledger_account_id), _posted_line(row))
    return found


def entry_descriptions(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(
        JournalEntry.objects.filter(id__in=list(entry_ids)).values_list("id", "description")
    )


def is_linked(entry_id: uuid.UUID) -> bool:
    return links.is_linked(entry_id)


def move_to_transit(
    actor: Actor, entry_id: uuid.UUID, line_no: int, reason: str, ctx: PostingContext
) -> uuid.UUID:
    """Reclassify one line of an entry onto Transfer in transit; returns the new entry's id."""
    entry = _entry(entry_id)
    transit = repositories.system_account(TRANSIT)
    moved = reclassification.reclassify(entry, line_no, transit.id, reason, actor, ctx)
    return moved.id


def link_pair(
    actor: Actor, outflow_entry_id: uuid.UUID, inflow_entry_id: uuid.UUID, audit: AuditActor
) -> uuid.UUID:
    """Link the entry that sent money to the one that received it; returns the link id."""
    link = links.link_entries(_entry(outflow_entry_id), _entry(inflow_entry_id), actor, audit)
    return link.id


def unlink_pair(link_id: uuid.UUID, reason: str, actor: Actor, audit: AuditActor) -> uuid.UUID:
    link = EntryLink.objects.select_related("from_entry", "to_entry").get(id=link_id)
    return links.unlink(link, reason, actor, audit).id


def default_fee_category_id() -> uuid.UUID | None:
    """Bank charges > Transfer fees, when the household still has it."""
    found: uuid.UUID | None = (
        Category.objects.filter(kind="expense", name="Transfer fees", active=True)
        .values_list("id", flat=True)
        .first()
    )
    return found


def post_transfer_fee(
    actor: Actor,
    *,
    on: dt.date,
    amount: Money,
    category_id: uuid.UUID | None,
    description: str,
    ctx: PostingContext,
    charged_to_ledger_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Post a charge as a fee. By default it is the difference between what left one account and
    what reached the other, charged to Transfer in transit so that account nets to zero; a
    premature-closure penalty is charged to the deposit itself."""
    category = categories.get_category(category_id) if category_id else None
    expense = repositories.system_account("SYS-HOUSEHOLD-EXPENSES")
    transit = (
        repositories.get_account(charged_to_ledger_id)
        if charged_to_ledger_id
        else repositories.system_account(TRANSIT)
    )
    if category is not None:
        categories.check_fits(category, expense.type)
    lines = get_template("fee")(
        amount=amount,
        expense_account=AccountRef(expense.id, expense.currency, expense.type),
        charged_to=AccountRef(transit.id, transit.currency, transit.type),
        category_id=category.id if category else None,
    )
    entry = posting.post(EntryDraft(on, description, JournalEntry.Kind.EXPENSE, lines), ctx)
    if category is not None:
        for line in JournalLine.objects.filter(entry=entry).select_related("ledger_account"):
            if line.ledger_account.type in categories.CATEGORY_KINDS:
                categories.tag_line(
                    line,
                    category,
                    source=CategoryTag.Source.OWNER
                    if actor.is_owner
                    else CategoryTag.Source.MEMBER,
                    actor=ctx.actor,
                )
    return entry.id


def penalty_category_id() -> uuid.UUID | None:
    """Bank charges > Premature closure penalty, when the household still has it."""
    found: uuid.UUID | None = (
        Category.objects.filter(kind="expense", name="Premature closure penalty", active=True)
        .values_list("id", flat=True)
        .first()
    )
    return found


def default_interest_category_id() -> uuid.UUID | None:
    """Interest > Deposit interest, when the household still has it."""
    found: uuid.UUID | None = (
        Category.objects.filter(kind="income", name="Deposit interest", active=True)
        .values_list("id", flat=True)
        .first()
    )
    return found


def post_interest_credit(
    actor: Actor,
    *,
    on: dt.date,
    gross: Money,
    tds: Money,
    receiving_ledger_id: uuid.UUID,
    category_id: uuid.UUID | None,
    description: str,
    ctx: PostingContext,
) -> uuid.UUID:
    """Post interest paid on a deposit: net to the receiving account, tax to Tax deducted at
    source, gross to interest income with its category. Returns the entry's id."""
    category = categories.get_category(category_id) if category_id else None
    income = repositories.system_account("SYS-HOUSEHOLD-INCOME")
    tds_account = repositories.system_account("SYS-TDS")
    receiving = repositories.get_account(receiving_ledger_id)
    if category is not None:
        categories.check_fits(category, income.type)
    lines = get_template("interest_credit")(
        gross=gross,
        tds=tds,
        receiving=AccountRef(receiving.id, receiving.currency, receiving.type),
        tds_account=AccountRef(tds_account.id, tds_account.currency, tds_account.type),
        income_account=AccountRef(income.id, income.currency, income.type),
        category_id=category.id if category else None,
    )
    entry = posting.post(EntryDraft(on, description, JournalEntry.Kind.INCOME, lines), ctx)
    if category is not None:
        for line in JournalLine.objects.filter(entry=entry).select_related("ledger_account"):
            if line.ledger_account.type in categories.CATEGORY_KINDS:
                categories.tag_line(
                    line,
                    category,
                    source=CategoryTag.Source.OWNER
                    if actor.is_owner
                    else CategoryTag.Source.MEMBER,
                    actor=ctx.actor,
                )
    return entry.id


def interest_totals(deposit_id: uuid.UUID) -> tuple[Decimal, Decimal]:
    """(gross interest, tax deducted) posted for a deposit, found by the deposit id recorded in
    each entry's source."""
    entries = JournalEntry.objects.filter(
        state=JournalEntry.State.POSTED, source_ref__deposit_id=str(deposit_id)
    )
    lines = JournalLine.objects.filter(entry__in=entries)
    gross = lines.filter(side="C", ledger_account__type="income").aggregate(t=Sum("amount"))["t"]
    tds = lines.filter(side="D", ledger_account__code="SYS-TDS").aggregate(t=Sum("amount"))["t"]
    return Decimal(gross or 0), Decimal(tds or 0)


def reverse_entry(actor: Actor, entry_id: uuid.UUID, reason: str, ctx: PostingContext) -> uuid.UUID:
    """Reverse a posted entry with no replacement; returns the reversal's id."""
    result = corrections.correct(_entry(entry_id), reason, None, actor, ctx)
    return result.reversal.id


def classify_outside_transfer(
    actor: Actor,
    entry_id: uuid.UUID,
    *,
    to_account_code: str,
    category_id: uuid.UUID | None,
    person_id: uuid.UUID | None,
    reason: str,
    ctx: PostingContext,
) -> uuid.UUID:
    """Move the Transfer-in-transit side of a one-sided transfer to a category, a receivable or a
    payable. Returns the reclassification entry's id."""
    entry = _entry(entry_id)
    transit = repositories.system_account(TRANSIT)
    line = JournalLine.objects.get(entry=entry, ledger_account_id=transit.id)
    target = repositories.system_account(to_account_code)
    category = categories.get_category(category_id) if category_id else None
    moved = reclassification.reclassify(
        entry,
        line.line_no,
        target.id,
        reason,
        actor,
        ctx,
        counterparty_person_id=person_id,
        category=category,
    )
    return moved.id


def already_classified(entry_id: uuid.UUID) -> bool:
    """True when the entry's Transfer-in-transit line has been moved elsewhere."""
    return EntryLink.objects.filter(
        to_entry_id=entry_id, link_type=EntryLink.LinkType.RECLASSIFIES
    ).exists()


def one_sided_transfers(
    tracked_ledger_ids: Iterable[uuid.UUID],
) -> list[TransferCandidate]:
    """Candidates whose other side is Transfer in transit and that were never reclassified away."""
    return [
        c
        for c in transfer_candidates(tracked_ledger_ids, kinds=("transfer",))
        if c.other_side == "transit" and c.line.entry_kind == "transfer"
    ]


def _entry(entry_id: uuid.UUID) -> JournalEntry:
    entry: JournalEntry = JournalEntry.objects.get(id=entry_id)
    return entry


def derived_context(audit: AuditActor, reason: str) -> PostingContext:
    """A posting context for entries the system makes on the owner's behalf (status Derived)."""
    return PostingContext(
        actor=audit,
        source_type=JournalEntry.SourceType.FEATURE,
        status=EntryStatus.Status.DERIVED,
        status_reason=reason,
        relocate_locked=True,
    )


def ledger_accounts_of_entries(
    entry_ids: Iterable[uuid.UUID], among: Iterable[uuid.UUID]
) -> dict[uuid.UUID, uuid.UUID]:
    """For each entry, the ledger account (out of `among`) one of its lines is on."""
    return dict(
        JournalLine.objects.filter(
            entry_id__in=list(entry_ids), ledger_account_id__in=list(among)
        ).values_list("entry_id", "ledger_account_id")
    )


def create_child_liability(
    *, name: str, parent_ledger_id: uuid.UUID, external_ref: uuid.UUID
) -> AccountInfo:
    """A liability account kept beside another one (the card's "EMI principal not yet billed").
    It takes the parent's currency and parties, so whoever sees the card sees it."""
    parent = repositories.get_account(parent_ledger_id)
    account = LedgerAccount.objects.create(
        code=f"FC-{external_ref.hex[:12].upper()}",
        name=name,
        type=LedgerAccount.Type.LIABILITY,
        currency=parent.currency,
        external_ref=external_ref,
    )
    for party in LedgerAccountParty.objects.filter(ledger_account_id=parent_ledger_id):
        LedgerAccountParty.objects.create(
            ledger_account=account, person_id=party.person_id, relation=party.relation
        )
    return AccountInfo(account.id, account.name, account.type, account.currency, account.state)


def post_emi_move(
    kind: str,
    *,
    on: dt.date,
    amount: Money,
    card_ledger_id: uuid.UUID,
    emi_ledger_id: uuid.UUID,
    description: str,
    ctx: PostingContext,
) -> uuid.UUID:
    """Post an `emi_conversion` or `emi_instalment` entry between a card and its EMI account."""
    card = repositories.get_account(card_ledger_id)
    emi = repositories.get_account(emi_ledger_id)
    args = {"amount": amount} if kind == "emi_conversion" else {"principal": amount}
    lines = get_template(kind)(
        card=AccountRef(card.id, card.currency, card.type),
        emi_principal=AccountRef(emi.id, emi.currency, emi.type),
        **args,
    )
    entry = posting.post(EntryDraft(on, description, JournalEntry.Kind.TRANSFER, lines), ctx)
    return entry.id


def entry_lines_on_account(
    ledger_account_id: uuid.UUID, entry_ids: Iterable[uuid.UUID]
) -> list[PostedLine]:
    """The posted lines of the given entries that sit on one account."""
    rows = JournalLine.objects.filter(
        ledger_account_id=ledger_account_id,
        entry_id__in=list(entry_ids),
        entry__state=JournalEntry.State.POSTED,
    ).select_related("entry")
    return [
        PostedLine(
            line_id=r.id,
            entry_id=r.entry_id,
            entry_date=r.entry.entry_date,
            entry_kind=r.entry.kind,
            description=r.entry.description,
            memo=r.memo,
            side=r.side,
            amount=Money(r.amount, r.currency),
            ledger_account_id=r.ledger_account_id,
        )
        for r in rows.order_by("entry__entry_date", "entry_id", "line_no")
    ]


@dataclass(frozen=True)
class DebitLine:
    """A debit on a liability account with what sits on the other side of its entry."""

    entry_id: uuid.UUID
    entry_date: dt.date
    entry_kind: str
    description: str
    amount: Money
    other_ledger_ids: tuple[uuid.UUID, ...]
    in_transit: bool  # the other side is Transfer in transit (one-sided until linked)
    linked: bool  # the entry is linked to its counterpart as a transfer


def debit_lines(ledger_account_id: uuid.UUID) -> list[DebitLine]:
    """Every posted debit on the account, oldest first (for a card: payments and credits)."""
    transit = repositories.system_account(TRANSIT)
    qs = JournalLine.objects.filter(
        ledger_account_id=ledger_account_id, side="D", entry__state=JournalEntry.State.POSTED
    ).select_related("entry")
    rows = list(qs.order_by("entry__entry_date", "entry_id", "line_no"))
    others: dict[uuid.UUID, list[uuid.UUID]] = {}
    for entry_id, account_id in (
        JournalLine.objects.filter(entry_id__in=[r.entry_id for r in rows])
        .exclude(ledger_account_id=ledger_account_id)
        .values_list("entry_id", "ledger_account_id")
    ):
        others.setdefault(entry_id, []).append(account_id)
    linked = _linked_entry_ids({r.entry_id for r in rows})
    return [
        DebitLine(
            entry_id=r.entry_id,
            entry_date=r.entry.entry_date,
            entry_kind=r.entry.kind,
            description=r.entry.description,
            amount=Money(r.amount, r.currency),
            other_ledger_ids=tuple(others.get(r.entry_id, [])),
            in_transit=transit.id in others.get(r.entry_id, []),
            linked=r.entry_id in linked,
        )
        for r in rows
    ]


def counterpart_entries(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """For each entry linked as one side of a transfer, the entry on the other side."""
    wanted = set(entry_ids)
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    rows = (
        EntryLink.objects.filter(
            Q(from_entry_id__in=wanted) | Q(to_entry_id__in=wanted),
            link_type=EntryLink.LinkType.TRANSFER_COUNTERPART,
            unlinks_link__isnull=True,
        )
        .filter(~Exists(undone))
        .values_list("from_entry_id", "to_entry_id")
    )
    pairs = list(rows)
    both_ways = {first: second for first, second in pairs} | {
        second: first for first, second in pairs
    }
    return {entry: both_ways[entry] for entry in wanted if entry in both_ways}


def register(
    actor: Actor,
    ledger_account_id: uuid.UUID,
    *,
    as_of: dt.date,
    date_from: dt.date | None,
    date_to: dt.date | None,
    search: str | None,
    oldest_first: bool,
    offset: int,
    limit: int,
) -> tuple[list[register_module.RegisterRow], bool, list[dict[str, Any]]]:
    """One page of an account's posted lines with the balance after each, and their entry views."""
    rows, more = register_module.account_register(
        actor,
        ledger_account_id,
        as_of=as_of,
        date_from=date_from,
        date_to=date_to,
        search=search,
        oldest_first=oldest_first,
        offset=offset,
        limit=limit,
    )
    unique = list({row.entry.id: row.entry for row in rows}.values())
    return rows, more, entries_module.entry_views(unique, actor)
