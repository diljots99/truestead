"""Tax profile: field-encrypted PAN, masked output, effective-dated versions (append-only)."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, errors
from pfm.tax.infrastructure import models as m

PURPOSE = "tax_pan"
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
STATUSES = {"resident", "other"}
BASES = {"receipt", "accrual"}


def latest(person_id: uuid.UUID, on: dt.date | None = None) -> m.Profile | None:
    qs = m.Profile.objects.filter(person_id=person_id)
    if on is not None:
        qs = qs.filter(valid_from__lte=on)
    return qs.order_by("-valid_from", "-created_at").first()


def masked_pan(profile: m.Profile | None) -> str | None:
    if profile is None or not profile.pan_last4:
        return None
    return f"XXXXXX{profile.pan_last4}"


def to_json(person_id: uuid.UUID, profile: m.Profile | None) -> dict[str, Any]:
    if profile is None:
        return {
            "person_id": str(person_id),
            "date_of_birth": None,
            "residential_status": "resident",
            "pan_masked": None,
            "interest_basis": "receipt",
            "valid_from": household_today().isoformat(),
        }
    return {
        "person_id": str(person_id),
        "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
        "residential_status": profile.residential_status,
        "pan_masked": masked_pan(profile),
        "interest_basis": profile.interest_basis,
        "valid_from": profile.valid_from.isoformat(),
    }


def get(actor: Actor, person_id: uuid.UUID) -> dict[str, Any]:
    access.require_view(actor, person_id)
    return to_json(person_id, latest(person_id))


def save(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, data: dict[str, Any]
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    status, basis = data.get("residential_status"), data.get("interest_basis")
    if status not in STATUSES or basis not in BASES:
        raise errors.Invalid("Choose a residential status and an interest basis.")
    pan = (data.get("pan") or "").strip().upper() or None
    if pan is not None and not PAN_RE.match(pan):
        raise errors.Invalid("A PAN has five letters, four digits and a letter.")
    raw_dob = data.get("date_of_birth")
    try:
        dob = dt.date.fromisoformat(raw_dob) if isinstance(raw_dob, str) and raw_dob else None
    except ValueError as exc:
        raise errors.Invalid("Enter the date of birth as YYYY-MM-DD.") from exc
    previous = latest(person_id)
    if dob is None and previous is not None:
        dob = previous.date_of_birth
    sealed = (
        fieldcrypt.seal(PURPOSE, pan) if pan else (previous.pan_encrypted if previous else None)
    )
    last4 = pan[-4:] if pan else (previous.pan_last4 if previous else None)
    row = m.Profile.objects.create(
        person_id=person_id,
        date_of_birth=dob,
        residential_status=status,
        pan_encrypted=sealed,
        pan_last4=last4,
        interest_basis=basis,
        valid_from=household_today(),
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit, "tax.profile", "tax_profile", row.id, None, {"id": str(row.id), "status": status}
    )
    return to_json(person_id, row)


def age_at_year_end(profile: m.Profile | None, financial_year: int) -> int | None:
    if profile is None or profile.date_of_birth is None:
        return None
    end = dt.date(financial_year + 1, 3, 31)
    dob = profile.date_of_birth
    return end.year - dob.year - ((end.month, end.day) < (dob.month, dob.day))


def full_pan(profile: m.Profile | None) -> str | None:
    """Unmasked PAN for an export that the owner explicitly opted into, after re-authentication."""
    if profile is None or profile.pan_encrypted is None:
        return None
    return fieldcrypt.unseal(PURPOSE, bytes(profile.pan_encrypted))
