"""What the assets module (F15) needs from the ledger: per-asset accounts, capitalising a purchase
line by a linked reclassification (the original entry is untouched), opening balances, disposal
postings and reversals. Assets never import ledger models (Principle VII); this is the one door."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, categories, opening, posting, visibility
from pfm.ledger.application.categorisation import settled_entry_ids
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.domain.entries import EntryDraft, Line, Side
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    EntryStatus,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

PENDING = "SYS-LOAN-PURCHASE-PENDING"
DISPOSAL = "SYS-ASSET-DISPOSAL"
EXPENSES = "SYS-HOUSEHOLD-EXPENSES"


@dataclass(frozen=True)
class LineInfo:
    line_id: uuid.UUID
    entry_id: uuid.UUID
    line_no: int
    entry_date: dt.date
    description: str
    side: str
    amount: Decimal
    currency: str
    account_id: uuid.UUID
    account_type: str
    account_code: str
    is_pending: bool
    category_id: uuid.UUID | None
    category_name: str | None
    settled: bool


def _info(
    row: JournalLine, tags: dict[uuid.UUID, CategoryTag], settled: set[uuid.UUID]
) -> LineInfo:
    tag = tags.get(row.id)
    return LineInfo(
        line_id=row.id,
        entry_id=row.entry_id,
        line_no=row.line_no,
        entry_date=row.entry.entry_date,
        description=row.entry.description,
        side=row.side,
        amount=Decimal(row.amount),
        currency=row.currency,
        account_id=row.ledger_account_id,
        account_type=row.ledger_account.type,
        account_code=row.ledger_account.code,
        is_pending=row.ledger_account.code == PENDING and row.ledger_account.is_system,
        category_id=tag.category_id if tag else None,
        category_name=tag.category.name if tag else None,
        settled=row.entry_id in settled,
    )


def _build(rows: list[JournalLine]) -> list[LineInfo]:
    tags = categories.current_tags([r.id for r in rows])
    settled = settled_entry_ids({r.entry_id for r in rows})
    return [_info(r, tags, settled) for r in rows]


def _is_purchase(row: JournalLine) -> bool:
    account = row.ledger_account
    if row.side != "D":
        return False
    return account.type == LedgerAccount.Type.EXPENSE or (
        account.is_system and account.code == PENDING
    )


def get_line(actor: Actor, line_id: uuid.UUID) -> LineInfo:
    row = (
        JournalLine.objects.filter(id=line_id, entry__state=JournalEntry.State.POSTED)
        .select_related("entry", "ledger_account")
        .first()
    )
    if row is None or not visibility.can_use(
        actor, row.ledger_account_id, row.ledger_account.is_system
    ):
        raise NotVisible("No such purchase.")
    return _build([row])[0]


def lines_by_ids(line_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, LineInfo]:
    rows = list(
        JournalLine.objects.filter(
            id__in=list(line_ids), entry__state=JournalEntry.State.POSTED
        ).select_related("entry", "ledger_account")
    )
    return {i.line_id: i for i in _build(rows)}


def purchase_lines(
    actor: Actor,
    *,
    since: dt.date | None = None,
    limit: int = 200,
) -> list[LineInfo]:
    """Posted debits on expense accounts (and loan-pending debits), newest first. Reversals and
    reversed entries are left out. Members see only what they could see in the ledger."""
    qs = JournalLine.objects.filter(entry__state=JournalEntry.State.POSTED, side="D").filter(
        ledger_account__type=LedgerAccount.Type.EXPENSE
    ) | JournalLine.objects.filter(
        entry__state=JournalEntry.State.POSTED,
        side="D",
        ledger_account__code=PENDING,
        ledger_account__is_system=True,
    )
    if since is not None:
        qs = qs.filter(entry__entry_date__gte=since)
    rows = list(
        qs.select_related("entry", "ledger_account").order_by("-entry__entry_date", "-id")[:limit]
    )
    seen = visibility.get_visibility().visible_ids(actor)
    out = [
        r for r in rows if seen is None or r.ledger_account.is_system or r.ledger_account_id in seen
    ]
    return [i for i in _build(out) if not i.settled]


def durable_category_ids(template_refs: Iterable[str]) -> list[uuid.UUID]:
    """The household's copies of starter categories, found by template reference prefix."""
    found: set[uuid.UUID] = set()
    for ref in template_refs:
        found.update(
            Category.objects.filter(template_ref__startswith=ref, active=True).values_list(
                "id", flat=True
            )
        )
    return sorted(found, key=str)


DURABLE_CATEGORIES = (
    ("exp.shopping.electronics", "Electronics", "exp.shopping"),
    ("exp.shopping.appliances", "Appliances", "exp.shopping"),
    ("exp.shopping.furniture", "Furniture", "exp.shopping"),
    ("exp.transport.vehicles", "Vehicles", "exp.transport"),
)


def ensure_durable_categories() -> list[uuid.UUID]:
    """The household's durable-purchase categories, adding any the starter tree lacks under their
    parent (add-only: a household's own renames and moves are respected, found by reference)."""
    ids: list[uuid.UUID] = []
    for ref, name, parent_ref in DURABLE_CATEGORIES:
        found = Category.objects.filter(template_ref=ref, kind=Category.Kind.EXPENSE).first()
        if found is None:
            parent = Category.objects.filter(template_ref=parent_ref).first()
            found = Category.objects.create(
                name=name, kind=Category.Kind.EXPENSE, parent=parent, template_ref=ref
            )
        ids.append(found.id)
    return ids


def _ref(account: LedgerAccount) -> AccountRef:
    return AccountRef(account.id, account.currency, account.type)


def create_asset_account(
    *,
    name: str,
    external_ref: uuid.UUID,
    holders: Iterable[uuid.UUID],
    responsible: Iterable[uuid.UUID],
    currency: str = "INR",
) -> uuid.UUID:
    account = LedgerAccount.objects.create(
        code=f"AS-{external_ref.hex[:12].upper()}",
        name=name,
        type=LedgerAccount.Type.ASSET,
        currency=currency,
        external_ref=external_ref,
    )
    accounts_port.set_parties(account.id, holders, responsible)
    return account.id  # type: ignore[no-any-return]


def set_parties(
    ledger_id: uuid.UUID, holders: Iterable[uuid.UUID], responsible: Iterable[uuid.UUID]
) -> None:
    accounts_port.set_parties(ledger_id, holders, responsible)


def rename(ledger_id: uuid.UUID, name: str) -> None:
    accounts_port.rename_account(ledger_id, name)


def balance(ledger_id: uuid.UUID, as_of: dt.date | None = None) -> Decimal:
    return accounts_port.balances([ledger_id], as_of)[ledger_id].amount


def derived_context(audit: AuditActor, reason: str) -> PostingContext:
    return accounts_port.derived_context(audit, reason)


@transaction.atomic
def capitalise_line(
    actor: Actor,
    audit: AuditActor,
    line_id: uuid.UUID,
    asset_ledger_id: uuid.UUID,
    amount: Decimal,
    reason: str,
    already_moved: Callable[[], Decimal] | None = None,
) -> uuid.UUID:
    """Move `amount` of a purchase line into the asset's account: a Derived reclassification
    linked to the original entry, which stays as it was. The line's category reverses with it so
    the category's spending total falls by exactly the amount moved."""
    row = (
        JournalLine.objects.select_for_update(of=("self",))
        .filter(id=line_id, entry__state=JournalEntry.State.POSTED)
        .select_related("entry", "ledger_account")
        .first()
    )
    if row is None or not visibility.can_use(
        actor, row.ledger_account_id, row.ledger_account.is_system
    ):
        raise NotVisible("No such purchase.")  # pragma: no cover
    if not _is_purchase(row):
        raise Problem("Only a purchase (money spent) can be turned into an asset.")
    if row.entry_id in settled_entry_ids({row.entry_id}):
        raise Conflict(
            "This purchase was corrected. Use the replacement instead."
        )  # pragma: no cover
    if amount <= 0:
        raise Problem("The amount to move must be above zero.")
    free = Decimal(row.amount) - (already_moved() if already_moved else Decimal(0))
    if amount > free:  # evaluated under the row lock, so two requests cannot both take it
        raise Conflict(f"Only {max(free, Decimal(0)):.2f} of this purchase is still free to move.")
    target = LedgerAccount.objects.filter(id=asset_ledger_id).first()
    if target is None or target.state != LedgerAccount.State.ACTIVE:
        raise Problem("The asset's account isn't open.")
    if target.currency != row.currency:
        raise Problem(f"The asset account doesn't use {row.currency}.")  # pragma: no cover
    source = Line(
        row.ledger_account_id,
        Side(row.side),
        Money(amount, row.currency),
        row.ledger_account.currency,
    )
    lines = get_template("reclassification")(line=source, to_account=_ref(target))
    draft = EntryDraft(
        row.entry.entry_date,
        f"Moved from {row.ledger_account.name} to asset {target.name}",
        JournalEntry.Kind.RECLASSIFICATION,
        lines,
    )
    derived = PostingContext(
        actor=audit,
        source_type=JournalEntry.SourceType.FEATURE,
        status=EntryStatus.Status.DERIVED,
        status_reason=f"asset registration of {row.entry_id} line {row.line_no}",
        relocate_locked=True,
    )
    new_entry = posting.post(draft, derived, reason=reason)
    tag = categories.current_tags([row.id]).get(row.id)
    if tag is not None:
        first = JournalLine.objects.select_related("ledger_account").get(entry=new_entry, line_no=1)
        categories.tag_line(first, tag.category, source=tag.source, actor=audit)
    EntryLink.objects.create(
        from_entry=new_entry,
        to_entry=row.entry,
        link_type=EntryLink.LinkType.RECLASSIFIES,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "capitalise",
        "journal_entry",
        row.entry_id,
        after={
            "line_no": row.line_no,
            "to_account": str(target.id),
            "amount": str(amount),
            "entry_id": str(new_entry.id),
        },
    )
    return new_entry.id


def post_opening(
    actor: Actor, ledger_id: uuid.UUID, as_of: dt.date, amount: Decimal, audit: AuditActor
) -> uuid.UUID:
    entry = opening.set_opening_balance(
        ledger_id,
        as_of,
        Money(amount, "INR"),
        actor,
        accounts_port.derived_context(audit, "asset recorded at its cost"),
    )
    return entry.id


def post_disposal(
    *,
    on: dt.date,
    asset_ledger_id: uuid.UUID,
    cost: Decimal,
    proceeds: Decimal,
    receipt_line_id: uuid.UUID | None,
    description: str,
    audit: AuditActor,
) -> uuid.UUID:
    """Close the asset's cost out of the books in one entry.

    Cr asset account (cost). Proceeds that arrived as income are taken out of income against the
    linked receipt (Dr that account). The difference lands in the system "Asset disposals"
    account: a loss debits it, a gain credits it.
    """
    asset = repositories.get_account(asset_ledger_id)
    disposal = repositories.system_account(DISPOSAL)
    lines: list[Line] = [Line(asset.id, Side.CREDIT, Money(cost, asset.currency), asset.currency)]
    debit_total = Decimal(0)
    if receipt_line_id is not None and proceeds > 0:
        receipt = (
            JournalLine.objects.filter(id=receipt_line_id).select_related("ledger_account").first()
        )
        if receipt is None or receipt.side != "C" or receipt.ledger_account.type != "income":
            raise Problem("Link the money you received: a payment recorded as income.")
        if Decimal(receipt.amount) < proceeds:
            raise Problem("The receipt is smaller than the proceeds.")
        lines.append(
            Line(
                receipt.ledger_account_id,
                Side.DEBIT,
                Money(proceeds, asset.currency),
                receipt.ledger_account.currency,
            )
        )
        debit_total += proceeds
    result = cost - debit_total
    if result > 0:
        lines.append(
            Line(disposal.id, Side.DEBIT, Money(result, asset.currency), disposal.currency)
        )
    elif result < 0:  # pragma: no branch
        lines.append(
            Line(disposal.id, Side.CREDIT, Money(-result, asset.currency), disposal.currency)
        )
    ctx = accounts_port.derived_context(audit, "asset disposal")
    entry = posting.post(
        EntryDraft(on, description, JournalEntry.Kind.ADJUSTMENT, tuple(lines)), ctx
    )
    return entry.id


def reverse_entry(actor: Actor, entry_id: uuid.UUID, reason: str, audit: AuditActor) -> uuid.UUID:
    return accounts_port.reverse_entry(
        actor, entry_id, reason, accounts_port.derived_context(audit, reason)
    )


def close_account(ledger_id: uuid.UUID) -> None:
    accounts_port.close_account(ledger_id)


def reopen_account(ledger_id: uuid.UUID) -> None:
    accounts_port.reopen_account(ledger_id)


def visible_account_ids(actor: Actor) -> set[uuid.UUID] | None:
    return visibility.get_visibility().visible_ids(actor)


def entry_amounts_on(ledger_id: uuid.UUID, entry_id: uuid.UUID) -> Decimal:
    return sum(
        (
            Decimal(r.amount)
            for r in JournalLine.objects.filter(entry_id=entry_id, ledger_account_id=ledger_id)
        ),
        start=Decimal(0),
    )


def entry_exists(actor: Actor, entry_id: uuid.UUID) -> bool:
    """True when a posted entry exists and the actor can see one of its accounts."""
    rows = JournalLine.objects.filter(
        entry_id=entry_id, entry__state=JournalEntry.State.POSTED
    ).select_related("ledger_account")
    if not rows:
        return False
    return any(
        visibility.can_use(actor, r.ledger_account_id, r.ledger_account.is_system) for r in rows
    )


def entry_lines(entry_id: uuid.UUID) -> list[LineInfo]:
    rows = list(
        JournalLine.objects.filter(entry_id=entry_id, entry__state=JournalEntry.State.POSTED)
        .select_related("entry", "ledger_account")
        .order_by("line_no")
    )
    return [i for r, i in zip(rows, _build(rows), strict=True) if _is_purchase(r)]


def entries_lines(entry_ids: Iterable[uuid.UUID]) -> list[LineInfo]:
    """`entry_lines` for many entries at once (their purchase lines, in entry then line order)."""
    rows = list(
        JournalLine.objects.filter(
            entry_id__in=list(entry_ids), entry__state=JournalEntry.State.POSTED
        )
        .select_related("entry", "ledger_account")
        .order_by("entry_id", "line_no")
    )
    return [i for r, i in zip(rows, _build(rows), strict=True) if _is_purchase(r)]


def is_reversal(entry_id: uuid.UUID) -> bool:
    return JournalEntry.objects.filter(id=entry_id, kind=JournalEntry.Kind.REVERSAL).exists()


def reversed_entry_of(entry_id: uuid.UUID) -> uuid.UUID | None:
    found: uuid.UUID | None = (
        JournalEntry.objects.filter(id=entry_id).values_list("reverses_entry_id", flat=True).first()
    )
    return found


def line_settled(line_id: uuid.UUID) -> bool:
    entry_id = JournalLine.objects.filter(id=line_id).values_list("entry_id", flat=True).first()
    return entry_id is None or entry_id in settled_entry_ids({entry_id})
