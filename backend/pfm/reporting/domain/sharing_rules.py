"""Share-link and guest-grant rules (FR-016a, FR-016b): pure, so they are easy to prove."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

DEFAULT_LINK_DAYS = 7
MAX_LINK_DAYS = 30
MIN_PASSWORD_LENGTH = 12
MAX_FAILED_ATTEMPTS = 10
LOCK_MINUTES = 15
TICKET_MINUTES = 5


class RuleError(ValueError):
    """A sharing rule was broken; the message is plain words."""


def link_expiry(now: dt.datetime, requested: dt.datetime | None) -> dt.datetime:
    latest = now + dt.timedelta(days=MAX_LINK_DAYS)
    if requested is None:
        return now + dt.timedelta(days=DEFAULT_LINK_DAYS)
    if requested <= now:
        raise RuleError("The link must expire in the future.")
    if requested > latest:
        raise RuleError(f"A link can last at most {MAX_LINK_DAYS} days.")
    return requested


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise RuleError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")


def check_max_downloads(value: int | None) -> int | None:
    if value is not None and value < 1:
        raise RuleError("The download limit must be at least 1.")
    return value


@dataclass(frozen=True)
class LinkState:
    revoked: bool
    removed: bool
    expires_at: dt.datetime
    max_downloads: int | None
    download_count: int


def link_status(state: LinkState, now: dt.datetime) -> str:
    """removed, revoked, expired, exhausted or active (derived on read, never stored)."""
    if state.removed:
        return "removed"
    if state.revoked:
        return "revoked"
    if state.expires_at <= now:
        return "expired"
    if state.max_downloads is not None and state.download_count >= state.max_downloads:
        return "exhausted"
    return "active"


def grant_status(stored: str, expires_at: dt.datetime, now: dt.datetime) -> str:
    """`expired` is derived from the date; there is no daily job."""
    if stored in ("revoked", "invited"):
        return stored
    return "expired" if expires_at <= now else stored


def export_fits_grant(
    export_start: dt.date,
    export_end: dt.date,
    export_type: str,
    periods: list[tuple[dt.date, dt.date]],
    pack_kinds: list[str],
) -> bool:
    """A linked export's period must lie inside a granted period and its type must be allowed."""
    return export_type in pack_kinds and any(
        s <= export_start and export_end <= e for s, e in periods
    )


def reauth_ok(
    reauthenticated_at: dt.datetime, requested_at: dt.datetime, window_seconds: int
) -> bool:
    """Accepted at 299 s, refused at 301 s (window 300)."""
    age = (requested_at - reauthenticated_at).total_seconds()
    return 0 <= age <= window_seconds
