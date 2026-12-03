"""Rule dry run and the per-line "why this category" explanation (FR-004)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from pfm.categorisation.application import engine
from pfm.categorisation.domain import matching
from pfm.categorisation.domain.matching import Facts
from pfm.categorisation.infrastructure.models import (
    CategorisationAttempt,
    CategorisationRule,
    Suggestion,
)
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.infrastructure.models import CategoryTag, JournalLine, LedgerAccount


def dry_run(sample: dict[str, Any]) -> dict[str, Any]:
    """Which rules match a sample and which wins, with specificity and tier."""
    facts = Facts(
        amount=Decimal(str(sample.get("amount", "0"))),
        direction=sample.get("direction", "debit"),
        account_id=uuid.UUID(sample["account_id"]) if sample.get("account_id") else None,
        narration=sample.get("narration", ""),
        payee_names=tuple(
            sample.get("payee_names") or ([sample["payee"]] if sample.get("payee") else [])
        ),
        vpa=sample.get("vpa", ""),
    )
    _, rules = engine.compile_rules()
    out = matching.resolve(rules, facts)
    return {
        "winner": _rule(out.winner) if out.winner else None,
        "tied": out.tied,
        "matches": [_rule(r) for r in rules if r.matches(facts)],
    }


def _rule(rule: matching.CompiledRule) -> dict[str, Any]:
    return {
        "id": str(rule.id),
        "name": rule.name,
        "tier": rule.tier,
        "specificity": rule.specificity,
        "category_id": str(rule.category_id) if rule.category_id else None,
        "confidence": engine.level_for(rule),
    }


def for_entry(actor: Actor, entry_id: uuid.UUID) -> list[dict[str, Any]]:
    if not visible_entries(actor).filter(id=entry_id).exists():
        raise NotVisible("No such entry.")
    out = []
    lines = JournalLine.objects.filter(
        entry_id=entry_id,
        ledger_account__type__in=[LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE],
    ).order_by("line_no")
    for line in lines:
        tags = list(CategoryTag.objects.filter(line=line).order_by("version"))
        current = tags[-1] if tags else None
        rule = (
            CategorisationRule.objects.filter(id=current.rule_id).first()
            if current and current.rule_id
            else None
        )
        attempt = (
            CategorisationAttempt.objects.filter(line_id=line.id).order_by("-created_at").first()
        )
        out.append(
            {
                "line_id": str(line.id),
                "category_id": str(current.category_id) if current else None,
                "source": current.source if current else None,
                "rule_id": str(current.rule_id) if current and current.rule_id else None,
                "rule_name": rule.name if rule else None,
                "confidence": str(current.confidence)
                if current and current.confidence is not None
                else None,
                "candidates": attempt.candidates if attempt else [],
                "outcome": attempt.outcome if attempt else None,
                "suggestions": [
                    {
                        "category_id": str(s.category_id) if s.category_id else None,
                        "confidence": str(s.confidence),
                    }
                    for s in Suggestion.objects.filter(line_id=line.id, state="pending")
                ],
                "history": [
                    {
                        "version": t.version,
                        "category_id": str(t.category_id),
                        "source": t.source,
                        "recorded_at": t.recorded_at.isoformat(),
                    }
                    for t in tags
                ],
            }
        )
    return out
