"""Policy numbers, nominee identifiers and claim references: protect on save, reveal on demand.

Same scheme as F02 account numbers through the shared `fieldcrypt` helper: AES-256-GCM per
household and purpose, a keyed blind index, last four only for display. A reveal is for the owner,
the proposer or a grantee with the area, is rate-limited and audited without the value.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.conf import settings

from pfm.audit.application.services import AuditActor, count_recent, record_audit
from pfm.common import fieldcrypt
from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors
from pfm.insurance.infrastructure.models import Claim, Policy, PolicyNominee

NUMBER = "insurance-policy-number"
NOMINEE = "insurance-nominee-id"
CLAIM = "insurance-claim-reference"
ACTION = "insurance_identifier.revealed"


def normalise(raw: str) -> str:
    cleaned = "".join(ch for ch in raw.strip().upper() if ch not in " -")
    if len(cleaned) < 4 or not cleaned.isascii() or not cleaned.replace("/", "").isalnum():
        raise errors.Invalid("An identifier has at least four letters or digits and no symbols.")
    return cleaned


def protect(purpose: str, raw: str) -> tuple[bytes, str, bytes]:
    value = normalise(raw)
    return fieldcrypt.seal(purpose, value), value[-4:], fieldcrypt.blind_index(purpose, value)


def set_number(policy: Policy, raw: str | None) -> None:
    if not raw:
        policy.number_ciphertext = policy.number_last4 = policy.number_index = None
        return
    policy.number_ciphertext, policy.number_last4, policy.number_index = protect(NUMBER, raw)


def find_by_number(raw: str) -> list[Policy]:
    index = fieldcrypt.blind_index(NUMBER, normalise(raw))
    return list(Policy.objects.filter(number_index=index).order_by("-term_start_date"))


def _check_rate(audit: AuditActor) -> dt.datetime:
    now = get_clock().now()
    limit = settings.REVEAL_RATE_LIMIT_PER_HOUR
    if count_recent(audit.actor_id, ACTION, now - dt.timedelta(hours=1)) >= limit:
        raise errors.RateLimited(f"You can reveal {limit} identifiers an hour. Try again later.")
    return now


def reveal_number(actor: Actor, audit: AuditActor, policy_id) -> tuple[str, dt.datetime]:  # type: ignore[no-untyped-def]
    policy, _vis = access.require(actor, policy_id, "details")
    if not actor.is_owner and actor.person_id != policy.proposer_person_id:
        raise errors.Forbidden("Only the owner or the proposer can see the full number.")
    if policy.number_ciphertext is None:
        raise errors.Invalid("No full number was saved, only the last four characters.")
    now = _check_rate(audit)
    value = fieldcrypt.unseal(NUMBER, bytes(policy.number_ciphertext))
    record_audit(
        audit,
        ACTION,
        "insurance_policy",
        policy.id,
        after={"field": "policy_number", "last4": policy.number_last4},
    )
    return value, now


def reveal_nominee(
    actor: Actor, audit: AuditActor, policy_id: uuid.UUID, nominee_id: uuid.UUID
) -> tuple[str, dt.datetime]:
    policy, _vis = access.require(actor, policy_id, "nominees")
    nominee = PolicyNominee.objects.filter(id=nominee_id, policy=policy).first()
    if nominee is None:
        raise errors.NotFound("No such nominee.")
    if nominee.identifier_ciphertext is None:
        raise errors.Invalid("No full identifier was saved for this nominee.")
    now = _check_rate(audit)
    value = fieldcrypt.unseal(NOMINEE, bytes(nominee.identifier_ciphertext))
    record_audit(
        audit,
        ACTION,
        "insurance_nominee",
        nominee.id,
        after={"field": "nominee_identifier", "last4": nominee.identifier_last4},
    )
    return value, now


def claim_reference(claim: Claim) -> str | None:
    return (
        None
        if claim.claim_reference_ciphertext is None
        else fieldcrypt.unseal(CLAIM, bytes(claim.claim_reference_ciphertext))
    )
