"""The categorisation pipeline (research R2 to R4, FR-001, FR-005, FR-006).

A posted entry is considered once per rule-set version. High-confidence results are applied through
the F01 tag write path; everything else becomes a suggestion or stays visible as uncategorised.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import F

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import facts as facts_port
from pfm.categorisation.application import payees, settings, starter
from pfm.categorisation.domain import confidence as conf
from pfm.categorisation.domain import matching, splits
from pfm.categorisation.domain.matching import CompiledRule, Facts
from pfm.categorisation.infrastructure.models import (
    CategorisationAttempt as Attempt,
)
from pfm.categorisation.infrastructure.models import (
    CategorisationRule,
    Suggestion,
)
from pfm.common.problems import Problem
from pfm.common.tenancy import current_tenant_id
from pfm.ledger.application import categories
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine, LedgerAccount

CATEGORY_TYPES = (LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE)
_cache: dict[uuid.UUID, tuple[int, list[CompiledRule]]] = {}


def compile_rules() -> tuple[int, list[CompiledRule]]:
    """The household's rules, compiled and cached per rule-set version."""
    tenant = current_tenant_id()
    row = settings.get()
    cached = _cache.get(tenant)
    if cached and cached[0] == row.ruleset_version:
        return cached
    from pfm.ledger.infrastructure.models import Category

    active = set(Category.objects.filter(active=True).values_list("id", flat=True))
    rules: list[CompiledRule] = []
    for r in CategorisationRule.objects.filter(enabled=True, deleted_at__isnull=True):
        if r.category_id is not None and r.category_id not in active:
            continue
        rules.append(
            CompiledRule(
                r.id,
                r.name,
                r.conditions,
                r.category_id,
                1,
                r.specificity,
                r.pinned_rank,
                r.conflict_flag,
                r.split_parts,
            )
        )
    if row.starter_rules_enabled:
        by_ref, off = starter.categories_by_ref(), starter.overrides()
        for s in starter.starter_rules():
            cat = by_ref.get(s["category_ref"])
            if cat is None or not cat.active or not off.get(s["key"], True):
                continue
            rules.append(
                CompiledRule(
                    starter.rule_id(s["key"]),
                    s["name"],
                    s["conditions"],
                    cat.id,
                    2,
                    matching.specificity(s["conditions"]),
                    key=s["key"],
                )
            )
    compiled = (row.ruleset_version, rules)
    _cache[tenant] = compiled
    return compiled


def clear_cache() -> None:
    _cache.clear()


def level_for(rule: CompiledRule) -> str:
    """R4: owner and learned rules are high; a starter rule only on an exact payee or UPI ID."""
    if rule.tier == 1:
        level = conf.HIGH
    else:
        exact = any(c["kind"] in ("payee_equals", "upi_id_equals") for c in rule.conditions)
        level = conf.HIGH if exact else conf.MEDIUM
    return conf.cap_at_medium(level) if rule.conflict_flag else level


@dataclass
class LineCtx:
    line: JournalLine
    facts: Facts
    payee_id: uuid.UUID | None


def _counter_account(entry_lines: list[JournalLine], line: JournalLine) -> uuid.UUID | None:
    return next(
        (
            other.ledger_account_id
            for other in entry_lines
            if other.id != line.id
            and other.ledger_account.type
            in (LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY)
        ),
        None,
    )


def _record(
    entry_id: uuid.UUID, line_id: uuid.UUID | None, version: int, outcome: str, **kw: Any
) -> None:
    Attempt.objects.get_or_create(
        entry_id=entry_id,
        line_id=line_id,
        ruleset_version=version,
        defaults={"outcome": outcome, **kw},
    )


@transaction.atomic
def categorise_entry(entry_id: uuid.UUID) -> list[str]:
    """Consider every untagged category line of one entry. Returns the outcomes recorded."""
    version, rules = compile_rules()
    entry = JournalEntry.objects.filter(id=entry_id, state=JournalEntry.State.POSTED).first()
    if entry is None:
        return []
    if entry.kind in (JournalEntry.Kind.TRANSFER, JournalEntry.Kind.REVERSAL):
        _record(entry_id, None, version, Attempt.Outcome.SKIPPED_TRANSFER)
        return [Attempt.Outcome.SKIPPED_TRANSFER]
    lines = list(entry.lines.select_related("ledger_account").order_by("line_no"))
    entry_facts = facts_port.get_provider().facts([entry_id]).get(entry_id)
    payee = payees.resolve(entry_facts) if entry_facts else None
    names: tuple[str, ...] = ()
    if payee is not None:
        names = (payee.name, *payees.aliases_of(payee))
    outcomes: list[str] = []
    auto = settings.get().auto_apply_high
    for line in lines:
        if line.ledger_account.type not in CATEGORY_TYPES:
            continue
        if CategoryTag.objects.filter(line=line).exists():
            continue
        if Attempt.objects.filter(
            entry_id=entry_id, line_id=line.id, ruleset_version=version
        ).exists():
            continue
        f = Facts(
            amount=line.amount,
            direction="debit" if line.side == "D" else "credit",
            account_id=_counter_account(lines, line),
            narration=(entry_facts.narration if entry_facts else entry.description),
            payee_names=names,
            vpa=(entry_facts.vpa or "") if entry_facts else "",
        )
        outcomes.append(_decide(line, entry, f, payee.id if payee else None, rules, version, auto))
    return outcomes


def _decide(
    line: JournalLine,
    entry: JournalEntry,
    f: Facts,
    payee_id: uuid.UUID | None,
    rules: list[CompiledRule],
    version: int,
    auto: bool,
) -> str:
    out = matching.resolve(rules, f)
    if out.tied:
        for cand in out.candidates:
            _suggest(line, cand, conf.numeric(conf.MEDIUM), Suggestion.Source.RULE)
        _record(
            entry.id,
            line.id,
            version,
            Attempt.Outcome.CONFLICT,
            candidates=[str(c.id) for c in out.candidates],
        )
        return Attempt.Outcome.CONFLICT
    if out.winner is None:
        return _refund_or_none(line, entry, f, payee_id, version)
    rule = out.winner
    level = level_for(rule)
    if rule.split_parts:
        try:
            parts = splits.apply(rule.split_parts, line.amount, line.currency)
        except splits.InvalidSplit:
            parts = None
        Suggestion.objects.get_or_create(
            line_id=line.id,
            category_id=None,
            state="pending",
            defaults={
                "entry_id": entry.id,
                "split_parts": parts,
                "confidence": conf.numeric(level),
                "source": Suggestion.Source.SPLIT,
                "rule_id": rule.id,
            },
        )
        _record(entry.id, line.id, version, Attempt.Outcome.SUGGESTED, rule_id=rule.id)
        return Attempt.Outcome.SUGGESTED
    assert rule.category_id is not None
    if level == conf.HIGH and auto:
        category = categories.get_category(rule.category_id)
        try:
            categories.tag_line(
                line,
                category,
                source="rule",
                actor=SYSTEM,
                rule_id=rule.id,
                confidence=conf.numeric(level),
            )
        except Problem as problem:
            locked = "locked" in problem.detail
            outcome = Attempt.Outcome.BLOCKED_LOCKED if locked else Attempt.Outcome.ERROR
            _record(entry.id, line.id, version, outcome, rule_id=rule.id, reason=problem.detail)
            return outcome
        if not rule.key:
            CategorisationRule.objects.filter(id=rule.id).update(usage_count=F("usage_count") + 1)
        Suggestion.objects.filter(line_id=line.id, state="pending").update(state="superseded")
        _record(entry.id, line.id, version, Attempt.Outcome.APPLIED, rule_id=rule.id)
        return Attempt.Outcome.APPLIED
    _suggest(line, rule, conf.numeric(level), Suggestion.Source.RULE)
    _record(entry.id, line.id, version, Attempt.Outcome.SUGGESTED, rule_id=rule.id)
    return Attempt.Outcome.SUGGESTED


def _suggest(line: JournalLine, rule: CompiledRule, confidence: Decimal, source: str) -> None:
    Suggestion.objects.get_or_create(
        line_id=line.id,
        category_id=rule.category_id,
        state="pending",
        defaults={
            "entry_id": line.entry_id,
            "confidence": confidence,
            "source": source,
            "rule_id": rule.id,
            "reason": f"Matches rule {rule.name}",
        },
    )


def _refund_or_none(
    line: JournalLine, entry: JournalEntry, f: Facts, payee_id: uuid.UUID | None, version: int
) -> str:
    """A credit from a payee with an earlier, at-least-as-large debit gets that category (Q14)."""
    category_id = refund_category(line, entry, payee_id) if f.direction == "credit" else None
    if category_id is not None:
        Suggestion.objects.get_or_create(
            line_id=line.id,
            category_id=category_id,
            state="pending",
            defaults={
                "entry_id": entry.id,
                "confidence": conf.numeric(conf.MEDIUM),
                "source": Suggestion.Source.REFUND,
                "reason": "Looks like a refund of an earlier purchase",
            },
        )
        _record(entry.id, line.id, version, Attempt.Outcome.SUGGESTED)
        return Attempt.Outcome.SUGGESTED
    _record(entry.id, line.id, version, Attempt.Outcome.NO_MATCH)
    return Attempt.Outcome.NO_MATCH


def refund_category(
    line: JournalLine, entry: JournalEntry, payee_id: uuid.UUID | None
) -> uuid.UUID | None:
    import datetime as dt

    from pfm.categorisation.infrastructure.models import EntryPayee

    if payee_id is None or line.ledger_account.type != LedgerAccount.Type.INCOME:
        return None
    earlier = (
        EntryPayee.objects.filter(payee_id=payee_id)
        .exclude(entry_id=entry.id)
        .values_list("entry_id", flat=True)
    )
    candidates = JournalLine.objects.filter(
        entry_id__in=list(earlier),
        side="D",
        ledger_account__type=LedgerAccount.Type.EXPENSE,
        amount__gte=line.amount,
        entry__entry_date__lte=entry.entry_date,
        entry__entry_date__gte=entry.entry_date - dt.timedelta(days=90),
    ).order_by("-entry__entry_date")
    for cand in candidates:
        tag = CategoryTag.objects.filter(line=cand).order_by("-version").first()
        if tag is not None and not tag.category.is_uncategorised and tag.category.active:
            return tag.category_id  # type: ignore[no-any-return]
    return None
