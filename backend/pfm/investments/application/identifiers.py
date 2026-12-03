"""Folio, demat, PRAN, UAN and wallet identifiers: protect on save, reveal on demand (R18).

Only the last four characters are ever read by a display path. A reveal is for the owner or a legal
holder, is rate-limited, and is audited without the value. The API adds the re-authentication gate.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.conf import settings

from pfm.audit.application.services import AuditActor, count_recent, record_audit
from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor
from pfm.investments.application.errors import InvalidHolding, NotAHolder, RateLimited
from pfm.investments.infrastructure import crypto
from pfm.investments.infrastructure.models import Holding, InvestmentHolderShare

ACTION = "investment_identifier.revealed"
KINDS = ("folio", "demat", "pran", "uan", "ppf_account", "wallet", "exchange_account")


def protect_onto(holding: Holding, raw: str, kind: str) -> None:
    """Set the encrypted identifier, its blind index and last four on an unsaved or new holding."""
    if kind not in KINDS:
        raise InvalidHolding(f"An identifier is one of {', '.join(KINDS)}.")
    try:
        sealed = crypto.protect(crypto.load_keyring(), holding.id, raw)
    except ValueError as exc:
        raise InvalidHolding(str(exc)) from exc
    holding.account_ref_ciphertext = sealed.ciphertext
    holding.account_ref_blind_index = sealed.index
    holding.account_ref_key_version = sealed.key_version
    holding.account_ref_last4 = sealed.last4
    holding.account_ref_kind = kind


def find_by_identifier(raw: str) -> list[uuid.UUID]:
    """Holdings carrying this identifier (through the keyed blind index, never a plain compare)."""
    index = crypto.blind_index(crypto.load_keyring(), crypto.normalise(raw))
    return list(Holding.objects.filter(account_ref_blind_index=index).values_list("id", flat=True))


def reveal(actor: Actor, audit: AuditActor, holding: Holding) -> tuple[str, dt.datetime]:
    if not actor.is_owner:
        held = InvestmentHolderShare.objects.filter(
            holding=holding, person_id=actor.person_id, legal_pct__gt=0
        ).exists()
        if not held:
            raise NotAHolder("Only the owner or a legal holder can see the full identifier.")
    if holding.account_ref_ciphertext is None:
        raise InvalidHolding("No full identifier was saved, only the last four characters.")
    now = get_clock().now()
    limit = settings.REVEAL_RATE_LIMIT_PER_HOUR
    if count_recent(audit.actor_id, ACTION, now - dt.timedelta(hours=1)) >= limit:
        raise RateLimited(f"You can reveal {limit} identifiers an hour. Try again later.")
    value = crypto.reveal(
        crypto.load_keyring(holding.account_ref_key_version),
        holding.id,
        bytes(holding.account_ref_ciphertext),
    )
    record_audit(
        audit, ACTION, "investment_holding", holding.id, after={"last4": holding.account_ref_last4}
    )
    return value, now
