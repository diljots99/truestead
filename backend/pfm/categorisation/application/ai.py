"""Optional AI category suggestions with the owner's own key (research R10, Q8).

Off until the owner saves a key. Only redacted payee text leaves the household, one request per
distinct payee, within a daily cap. Replies outside the category list are discarded, and results
are low-confidence suggestions that a person accepts: they are never applied automatically.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from typing import Any, Protocol

from django.db import transaction

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.categorisation.application import payees, triage
from pfm.categorisation.domain.redact import redact
from pfm.categorisation.infrastructure.models import AiProviderCredential, Suggestion
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.documents.application import keys
from pfm.ledger.infrastructure.models import Category

PURPOSE = "categorisation-ai-key"
LOW_CONFIDENCE = "0.4000"
PROVIDERS = ("anthropic",)


class CategorySuggester(Protocol):
    def suggest(self, payee_text: str, category_names: list[str]) -> str | None: ...


SuggesterFactory = Callable[[str], CategorySuggester]
_factory: SuggesterFactory | None = None


def set_factory(factory: SuggesterFactory | None) -> None:
    """Tests replace the network adapter."""
    global _factory
    _factory = factory


def _build(api_key: str) -> CategorySuggester:
    if _factory is not None:
        return _factory(api_key)
    from pfm.categorisation.infrastructure.ai_provider import AnthropicSuggester

    return AnthropicSuggester(api_key)


def _row() -> AiProviderCredential | None:
    return AiProviderCredential.objects.first()


def status() -> dict[str, Any]:
    """Whether AI suggestions are on. The key is never part of this."""
    row = _row()
    if row is None or not row.enabled:
        return {"enabled": False, "provider": None, "daily_group_cap": 200, "last_used_at": None}
    return {
        "enabled": True,
        "provider": row.provider,
        "daily_group_cap": row.daily_group_cap,
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
    }


@transaction.atomic
def save_key(
    provider: str, api_key: str, daily_group_cap: int, audit: AuditActor
) -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise Problem("Pick a supported provider.")
    if len(api_key.strip()) < 8:
        raise Problem("That key looks too short.")
    if not 1 <= daily_group_cap <= 2000:
        raise Problem("The daily limit is between 1 and 2000.")
    ciphertext = keys.wrap(api_key.strip().encode(), PURPOSE)
    row = _row()
    if row is None:
        row = AiProviderCredential(key_ciphertext=ciphertext)
    row.provider, row.key_ciphertext = provider, ciphertext
    row.daily_group_cap, row.enabled = daily_group_cap, True
    row.save()
    record_audit(
        audit, "update", "ai_provider", row.id, after={"provider": provider, "enabled": True}
    )
    return status()


@transaction.atomic
def revoke(audit: AuditActor) -> None:
    row = _row()
    if row is None:
        return
    row.delete()
    record_audit(audit, "delete", "ai_provider", row.id, before={"enabled": True})


def _candidates() -> dict[str, list[Any]]:
    """Untagged lines without a pending suggestion, grouped by payee name."""
    groups: dict[str, list[Any]] = defaultdict(list)
    for line in triage.review_lines():
        if Suggestion.objects.filter(line_id=line.id, state="pending").exists():
            continue
        payee = payees.current_payee(line.entry_id)
        groups[payee.name if payee else line.entry.description].append(line)
    return groups


def suggest_for_untagged(audit: AuditActor = SYSTEM) -> int:
    """Ask the provider once per distinct payee; returns the number of suggestions saved."""
    row = _row()
    if row is None or not row.enabled:
        return 0
    today = get_clock().now().date()
    if row.used_on != today:
        row.used_on, row.used_today = today, 0
    suggester = _build(keys.unwrap(bytes(row.key_ciphertext), PURPOSE).decode())
    saved, asked, digest = 0, 0, hashlib.sha256()
    for name, lines in _candidates().items():
        if row.used_today >= row.daily_group_cap:
            break
        kind = "income" if lines[0].ledger_account.type == "income" else "expense"
        choices = {
            c.name: c
            for c in Category.objects.filter(kind=kind, active=True, is_uncategorised=False)
        }
        text = redact(name)
        reply = suggester.suggest(text, sorted(choices))
        row.used_today += 1
        asked += 1
        digest.update(text.encode())
        category = choices.get(reply or "")
        if category is None:
            continue
        for line in lines:
            _, made = Suggestion.objects.get_or_create(
                line_id=line.id,
                category_id=category.id,
                state="pending",
                defaults={
                    "entry_id": line.entry_id,
                    "confidence": LOW_CONFIDENCE,
                    "source": Suggestion.Source.AI,
                    "reason": "Suggested by your AI provider",
                },
            )
            saved += int(made)
    row.last_used_at = get_clock().now()
    row.save()
    if asked:
        record_audit(
            audit,
            "ai_suggest",
            "ai_provider",
            row.id,
            after={"requests": asked, "suggestions": saved, "redacted_sha256": digest.hexdigest()},
        )
    return saved
