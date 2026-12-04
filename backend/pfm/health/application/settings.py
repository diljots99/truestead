"""Settings versions: lazy first version, save, reset, list (T015, T047). Append-only; audited."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.health.application import errors
from pfm.health.domain import settings_rules as rules
from pfm.health.domain.defaults import DEFAULT_BANDS, DEFAULT_WEIGHTS
from pfm.health.domain.types import ALL_KEYS, BandPoint, Key, Settings
from pfm.health.infrastructure import models as m
from pfm.health.infrastructure import repositories as repo

PAGE = 20


def _defaults(origin: str) -> Settings:
    return Settings(0, get_clock().now(), origin, None, dict(DEFAULT_WEIGHTS), dict(DEFAULT_BANDS))


def current_row() -> m.SettingsVersion:
    """The version in force; the first one is made from the defaults when nobody has saved yet."""
    row = repo.latest_version()
    return row or repo.create_version(_defaults("defaults"), "defaults", None, "system")


def current() -> Settings:
    return repo.load_version(current_row())


def in_force_at(moment: dt.datetime) -> m.SettingsVersion:
    return repo.version_in_force(moment) or current_row()


def as_json(s: Settings) -> dict[str, Any]:
    return {
        "version_no": s.version_no,
        "effective_from": s.effective_from.isoformat(),
        "origin": s.origin,
        "note": s.note,
        "weights": {k.value: f"{s.weights[k].normalize():f}" for k in ALL_KEYS},
        "bands": [
            {
                "component_key": k.value,
                "points": [
                    {
                        "threshold": f"{p.threshold.normalize():f}",
                        "score": f"{p.score.normalize():f}",
                    }
                    for p in s.bands[k]
                ],
            }
            for k in ALL_KEYS
        ],
    }


def _decimal(raw: object, what: str) -> Decimal:
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise errors.InvalidSettings(f"{what} must be a number.") from exc
    if not value.is_finite() or isinstance(raw, bool):
        raise errors.InvalidSettings(f"{what} must be a number.")
    return value


def _parse_key(raw: object) -> Key:
    try:
        return Key(str(raw))
    except ValueError as exc:
        raise errors.InvalidSettings("That is not a component.") from exc


def save(body: dict[str, Any], if_match: str | None, audit: AuditActor) -> Settings:
    before_row = current_row()
    before = repo.load_version(before_row)
    if if_match is None or if_match.strip('"') != str(before.version_no):
        raise errors.VersionMismatch("Reload the settings and try again.")
    raw_weights = body.get("weights")
    if not isinstance(raw_weights, dict):
        raise errors.InvalidSettings("Send a weight for every component.")
    weights = {_parse_key(k): _decimal(v, "A weight") for k, v in raw_weights.items()}
    bands = dict(before.bands)
    for item in body.get("bands") or []:
        key = _parse_key(item.get("component_key"))
        points = tuple(
            BandPoint(
                _decimal(p.get("threshold"), "A threshold"), _decimal(p.get("score"), "A score")
            )
            for p in item.get("points") or []
        )
        bands[key] = points
    try:
        rules.validate_weights(weights)
        for key, points in bands.items():
            rules.validate_bands(key, points)
    except rules.SettingsError as exc:
        if exc.difference is not None:
            raise errors.WeightsDoNotTotal(str(exc), difference=str(exc.difference)) from exc
        raise errors.InvalidSettings(str(exc)) from exc
    note = body.get("note")
    new = Settings(
        0, get_clock().now(), "edited", note if isinstance(note, str) else None, weights, bands
    )
    row = repo.create_version(new, "edited", new.note, audit.actor_id)
    saved = repo.load_version(row)
    record_audit(
        audit, "health.settings.saved", "health_settings", row.id, as_json(before), as_json(saved)
    )
    return saved


def reset(audit: AuditActor) -> Settings:
    before = current()
    row = repo.create_version(
        _defaults("reset_to_defaults"), "reset_to_defaults", None, audit.actor_id
    )
    saved = repo.load_version(row)
    record_audit(
        audit, "health.settings.reset", "health_settings", row.id, as_json(before), as_json(saved)
    )
    return saved


def versions(cursor: str | None) -> dict[str, Any]:
    current_row()
    try:
        before = int(cursor) if cursor else None
    except ValueError as exc:
        raise errors.Problem("That page marker isn't valid.") from exc
    rows = repo.versions_page(before, PAGE + 1)
    page = rows[:PAGE]
    more = len(rows) > PAGE
    return {
        "items": [as_json(repo.load_version(r)) for r in page],
        "next_cursor": str(page[-1].version_no) if more else None,
    }
