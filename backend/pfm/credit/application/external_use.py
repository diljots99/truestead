"""The external-use path (T111; FR-002a, research R12): masked preview, owner confirmation, audit.

Off unless the owner enabled the assistant connector or AI reading. Masking is server side only;
nothing leaves in this module except what the owner previewed and confirmed.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable

from django.conf import settings as django_settings

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.ids import uuid7
from pfm.credit.application import access, errors, reports
from pfm.credit.domain import masking
from pfm.documents.application import extraction
from pfm.identity.application.membership import Actor

DESTINATIONS = ("assistant_connector", "ai_reading")
_released: dict[str, Callable[[str], None]] = {}


def register_destination(name: str, release: Callable[[str], None]) -> None:
    _released[name] = release


def enabled(destination: str) -> bool:
    flag = {
        "assistant_connector": "CREDIT_ASSISTANT_CONNECTOR_ENABLED",
        "ai_reading": "CREDIT_AI_READING_ENABLED",
    }
    return bool(getattr(django_settings, flag[destination], False))


def _sample(actor: Actor, report_id: uuid.UUID, destination: str) -> tuple[str, str]:
    access.require_owner(actor)
    if destination not in DESTINATIONS:
        raise errors.Invalid("That is not a destination credit data can be previewed for.")
    if not enabled(destination):
        raise errors.Conflict("Sending report text to an assistant or AI service is switched off.")
    report = reports.get(actor, report_id)
    text = extraction.document_text(report.document_id) or ""
    masked = masking.mask_for_external(text)
    digest = hashlib.sha256(
        f"{masking.MASKING_VERSION}|{destination}|{masked}".encode()
    ).hexdigest()
    return masked, digest


def preview(actor: Actor, report_id: uuid.UUID, destination: str) -> dict[str, str]:
    masked, digest = _sample(actor, report_id, destination)
    return {
        "destination": destination,
        "masked_text": masked,
        "sample_hash": digest,
        "masking_version": masking.MASKING_VERSION,
    }


def submit(actor: Actor, audit: AuditActor, report_id: uuid.UUID, sample_hash: str) -> uuid.UUID:
    """Release a sample the owner previewed. The hash must match a current preview."""
    for destination in DESTINATIONS:
        if not enabled(destination):
            continue
        masked, digest = _sample(actor, report_id, destination)
        if digest != sample_hash:
            continue
        submission = uuid7()
        record_audit(
            audit,
            "credit.external_submission",
            "credit_report",
            report_id,
            after={
                "submission_id": str(submission),
                "sample_hash": digest,
                "destination": destination,
                "masking_version": masking.MASKING_VERSION,
            },
        )
        release = _released.get(destination)
        if release is not None:
            release(masked)
        return submission
    access.require_owner(actor)
    raise errors.Conflict("That sample does not match a current preview. Preview it again.")
