"""Learning from corrections, rule proposals and apply-to-past (research R7, FR-013 to FR-015)."""

from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application import engine, payees, rules
from pfm.categorisation.application import facts as facts_port
from pfm.categorisation.domain import learning as domain
from pfm.categorisation.domain.matching import Facts
from pfm.categorisation.infrastructure.models import (
    CategorisationRule,
    Correction,
    EntryPayee,
    RuleApplicationPreview,
    RuleProposal,
    Suggestion,
)
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.ledger.application.categorisation import TagItem, assign
from pfm.ledger.application.events import CategoryTagged
from pfm.ledger.infrastructure.models import Category, CategoryTag, JournalLine, LedgerAccount

PROPOSAL_DAYS = 90
APPLY_CAP = 2000
PREVIEW_MINUTES = 15
HUMAN = {CategoryTag.Source.OWNER, CategoryTag.Source.MEMBER}


class ImpactChanged(Conflict):
    code = "impact_changed"
    title = "The lines changed since the preview"


def on_category_tagged(event: CategoryTagged) -> None:
    """A person set a category: record the correction, supersede suggestions, maybe propose."""
    Suggestion.objects.filter(line_id=event.line_id, state="pending").update(state="superseded")
    if event.source not in HUMAN:
        return
    old = (
        Category.objects.filter(id=event.old_category_id).first() if event.old_category_id else None
    )
    direction = (
        Correction.Direction.RECATEGORISED
        if old is not None and not old.is_uncategorised
        else Correction.Direction.FIRST_TAG
    )
    new = Category.objects.get(id=event.new_category_id)
    if new.is_uncategorised:
        return
    payee = payees.current_payee(event.entry_id)
    correction = Correction.objects.create(
        line_id=event.line_id,
        entry_id=event.entry_id,
        from_category_id=event.old_category_id,
        to_category_id=event.new_category_id,
        payee_id=payee.id if payee else None,
        direction=direction,
    )
    if payee is not None:
        _maybe_propose(correction, payee, event)


def _history(payee_id: uuid.UUID, exclude_line: uuid.UUID) -> list[domain.HistoryItem]:
    entry_ids = EntryPayee.objects.filter(payee_id=payee_id).values_list("entry_id", flat=True)
    out: list[domain.HistoryItem] = []
    for line in JournalLine.objects.filter(
        entry_id__in=list(entry_ids),
        ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
    ).exclude(id=exclude_line):
        tag = (
            CategoryTag.objects.filter(line=line)
            .order_by("-version")
            .select_related("category")
            .first()
        )
        if tag and tag.source in HUMAN and not tag.category.is_uncategorised:
            out.append(domain.HistoryItem(tag.category_id, line.amount))
    return out


def _maybe_propose(correction: Correction, payee: Any, event: CategoryTagged) -> None:
    if RuleProposal.objects.filter(
        state="pending", conditions__0__value=payee.name, category_id=event.new_category_id
    ).exists():
        return
    covered = CategorisationRule.objects.filter(
        enabled=True, deleted_at__isnull=True, category_id=event.new_category_id
    )
    if any(
        c.get("kind") == "payee_equals" and c.get("value") == payee.name
        for r in covered
        for c in r.conditions
    ):
        return
    line = JournalLine.objects.get(id=event.line_id)
    proposal, alternatives = domain.propose(
        event.new_category_id, line.amount, _history(payee.id, event.line_id)
    )
    direction = "debit" if line.side == "D" else "credit"
    base = [
        {"kind": "payee_equals", "value": payee.name},
        {"kind": "direction_is", "value": direction},
    ]
    if proposal is None and not alternatives:
        return
    chosen = proposal or alternatives[0]
    conditions = list(base)
    if chosen.amount_min is not None:
        conditions.append(
            {"kind": "amount_between", "min": str(chosen.amount_min), "max": str(chosen.amount_max)}
        )
    RuleProposal.objects.create(
        name=f"Always use this for {payee.name}",
        conditions=conditions,
        category_id=chosen.category_id,
        conflict_flag=chosen.conflict_flag,
        alternatives=[
            {
                "category_id": str(a.category_id),
                "conflict_flag": a.conflict_flag,
                "reason": a.reason,
                "amount_min": str(a.amount_min) if a.amount_min is not None else None,
                "amount_max": str(a.amount_max) if a.amount_max is not None else None,
            }
            for a in alternatives
        ],
        correction_id=correction.id,
        expires_at=get_clock().now() + dt.timedelta(days=PROPOSAL_DAYS),
    )


def list_proposals(state: str = "pending") -> list[RuleProposal]:
    return list(RuleProposal.objects.filter(state=state).order_by("-created_at"))


def get_proposal(proposal_id: uuid.UUID) -> RuleProposal:
    proposal = RuleProposal.objects.filter(id=proposal_id).first()
    if proposal is None:
        raise NotVisible("No such proposal.")
    return proposal  # type: ignore[no-any-return]


@transaction.atomic
def accept(proposal: RuleProposal, edits: dict[str, Any], audit: AuditActor) -> CategorisationRule:
    if proposal.state != RuleProposal.State.PENDING:
        raise Conflict(f"This proposal is already {proposal.state}.")
    origin = "assistant" if proposal.source == "assistant" else "learned"
    rule = rules.create(
        {
            "name": edits.get("name", proposal.name),
            "conditions": edits.get("conditions", proposal.conditions),
            "category_id": edits.get("category_id", proposal.category_id),
        },
        audit,
        origin=origin,
        conflict_flag=proposal.conflict_flag,
        learned_from_correction_id=proposal.correction_id,
    )
    proposal.state = RuleProposal.State.ACCEPTED
    proposal.rule_id = rule.id
    proposal.save()
    record_audit(audit, "accept", "rule_proposal", proposal.id, after={"rule_id": str(rule.id)})
    return rule


@transaction.atomic
def dismiss(proposal: RuleProposal, audit: AuditActor) -> RuleProposal:
    if proposal.state != RuleProposal.State.PENDING:
        raise Conflict(f"This proposal is already {proposal.state}.")
    proposal.state = RuleProposal.State.DISMISSED
    proposal.save()
    record_audit(audit, "dismiss", "rule_proposal", proposal.id)
    return proposal


def expire_old() -> int:
    return RuleProposal.objects.filter(state="pending", expires_at__lt=get_clock().now()).update(
        state="expired"
    )


def create_assistant_proposal(data: dict[str, Any], audit: AuditActor) -> RuleProposal:
    """An assistant may only propose; nothing takes effect until the owner accepts (R11, Q9)."""
    from pfm.categorisation.domain import matching

    try:
        conditions = matching.validate(data.get("conditions"))
    except matching.InvalidConditions as exc:
        raise rules.InvalidRule(str(exc)) from exc
    category = Category.objects.filter(id=data.get("category_id"), active=True).first()
    if category is None:
        raise rules.InvalidRule("Pick an active category.")
    proposal = RuleProposal.objects.create(
        source=RuleProposal.Source.ASSISTANT,
        name=data.get("name") or rules.default_name(conditions),
        conditions=conditions,
        category_id=category.id,
        expires_at=get_clock().now() + dt.timedelta(days=PROPOSAL_DAYS),
    )
    record_audit(audit, "propose", "rule_proposal", proposal.id, after={"source": "assistant"})
    return proposal  # type: ignore[no-any-return]


# ---------------------------------------------------------------- apply to the past
def line_facts(lines: list[JournalLine]) -> dict[uuid.UUID, Facts]:
    entry_ids = {ln.entry_id for ln in lines}
    provided = facts_port.get_provider().facts(entry_ids)
    payee_by_entry = {}
    for ep in (
        EntryPayee.objects.filter(entry_id__in=entry_ids)
        .order_by("version")
        .select_related("payee")
    ):
        payee_by_entry[ep.entry_id] = ep.payee
    siblings: dict[uuid.UUID, list[JournalLine]] = {}
    for ln in JournalLine.objects.filter(entry_id__in=entry_ids).select_related("ledger_account"):
        siblings.setdefault(ln.entry_id, []).append(ln)
    out: dict[uuid.UUID, Facts] = {}
    for ln in lines:
        ef = provided.get(ln.entry_id)
        payee = payee_by_entry.get(ln.entry_id)
        names = (payee.name, *payees.aliases_of(payee)) if payee else ()
        out[ln.id] = Facts(
            amount=ln.amount,
            direction="debit" if ln.side == "D" else "credit",
            account_id=engine._counter_account(siblings[ln.entry_id], ln),
            narration=ef.narration if ef else "",
            payee_names=names,
            vpa=(ef.vpa or "") if ef else "",
        )
    return out


def _hash(ids: list[uuid.UUID]) -> str:
    return hashlib.sha256(",".join(sorted(str(i) for i in ids)).encode()).hexdigest()


def matching_lines(rule: CategorisationRule) -> list[JournalLine]:
    from pfm.categorisation.application import triage
    from pfm.categorisation.domain.matching import CompiledRule

    compiled = CompiledRule(
        rule.id, rule.name, rule.conditions, rule.category_id, 1, rule.specificity
    )
    lines = list(triage.review_lines())
    facts = line_facts(lines)
    return [ln for ln in lines if compiled.matches(facts[ln.id])]


def locked_split(lines: list[JournalLine]) -> tuple[list[JournalLine], list[JournalLine]]:
    from pfm.ledger.application import periods

    open_, locked = [], []  # type: ignore[var-annotated]
    for ln in lines:
        (locked if periods.is_locked(ln.entry.entry_date) else open_).append(ln)
    return open_, locked


def apply_preview(rule: CategorisationRule) -> RuleApplicationPreview:
    if rule.category_id is None:
        raise Problem("Only a single-category rule can be applied to past lines.")
    lines = matching_lines(rule)
    if len(lines) > APPLY_CAP:
        raise Problem(
            f"That would change {len(lines)} lines; the limit is {APPLY_CAP}. Narrow the rule."
        )
    open_, locked = locked_split(lines)
    preview = RuleApplicationPreview.objects.create(
        kind="rule",
        rule_id=rule.id,
        category_id=rule.category_id,
        line_ids=[str(ln.id) for ln in open_],
        line_set_hash=_hash([ln.id for ln in open_]),
        expires_at=get_clock().now() + dt.timedelta(minutes=PREVIEW_MINUTES),
    )
    preview.locked_count = len(locked)
    return preview  # type: ignore[no-any-return]


@transaction.atomic
def apply(rule: CategorisationRule, token: str, actor: Any, audit: AuditActor) -> int:
    preview = RuleApplicationPreview.objects.filter(id=token, rule_id=rule.id).first()
    now = get_clock().now()
    if preview is None or preview.used_at is not None or preview.expires_at < now:
        raise NotVisible("That preview is gone. Preview again.")
    current = [ln for ln in matching_lines(rule) if str(ln.id) in set(preview.line_ids)]
    if _hash([ln.id for ln in current]) != preview.line_set_hash:
        raise ImpactChanged("These lines changed since you looked. Preview again.")
    return bulk_tag(current, rule.category_id, actor, audit, preview)  # type: ignore[arg-type]


def bulk_tag(
    lines: list[JournalLine],
    category_id: uuid.UUID,
    actor: Any,
    audit: AuditActor,
    preview: RuleApplicationPreview | None = None,
) -> int:
    if len(lines) > 1 and not actor.is_owner:
        raise Problem("Only the owner can change many lines at once.")
    items = [TagItem(ln.entry_id, ln.line_no, category_id) for ln in lines]
    for start in range(0, len(items), 500):
        assign(items[start : start + 500], actor, audit)
    if preview is not None:
        preview.used_at = get_clock().now()
        preview.save()
    return len(items)
