"""Tenant-scoped persistence for settings versions and snapshots. The default managers fail closed
when no household is active."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction

from pfm.health.domain.types import ALL_KEYS, BandPoint, Input, Key, Outcome, Settings, StaleAccount
from pfm.health.infrastructure import models as m


def _settings_of(version: m.SettingsVersion) -> Settings:
    weights = {Key(w.component_key): w.weight_pct for w in version.weights.all()}
    points: dict[Key, list[tuple[int, BandPoint]]] = {k: [] for k in ALL_KEYS}
    for b in version.bands.all():
        points[Key(b.component_key)].append((b.position, BandPoint(b.threshold, b.score)))
    bands = {k: tuple(p for _, p in sorted(v, key=lambda t: t[0])) for k, v in points.items()}
    return Settings(
        version.version_no, version.effective_from, version.origin, version.note, weights, bands
    )


def latest_version() -> m.SettingsVersion | None:
    return m.SettingsVersion.objects.order_by("-version_no").first()


def create_version(
    settings: Settings, origin: str, note: str | None, actor: str
) -> m.SettingsVersion:
    with transaction.atomic():
        last = latest_version()
        version: m.SettingsVersion = m.SettingsVersion.objects.create(
            version_no=(last.version_no + 1) if last else 1,
            effective_from=settings.effective_from,
            origin=origin,
            note=note,
            created_by=actor,
        )
        for key in ALL_KEYS:
            m.ComponentSetting.objects.create(
                version=version, component_key=key.value, weight_pct=settings.weights[key]
            )
            for position, point in enumerate(settings.bands[key], start=1):
                m.BandPoint.objects.create(
                    version=version,
                    component_key=key.value,
                    position=position,
                    threshold=point.threshold,
                    score=point.score,
                )
    return version


def load_version(version: m.SettingsVersion) -> Settings:
    return _settings_of(version)


def versions_page(before: int | None, limit: int) -> list[m.SettingsVersion]:
    qs = m.SettingsVersion.objects.order_by("-version_no")
    if before is not None:
        qs = qs.filter(version_no__lt=before)
    return list(qs[:limit])


def version_in_force(at: dt.datetime) -> m.SettingsVersion | None:
    """The last version saved by that moment, or the first one ever saved when none had been."""
    found = m.SettingsVersion.objects.filter(effective_from__lte=at).order_by("-version_no").first()
    return found or m.SettingsVersion.objects.order_by("version_no").first()


def snapshot_filter(
    person: uuid.UUID | None, basis: str, as_of: dt.date
) -> m.models.QuerySet[m.Snapshot]:  # type: ignore[name-defined]
    qs = m.Snapshot.objects.filter(basis=basis, as_of=as_of)
    return (
        qs.filter(scope_kind="household")
        if person is None
        else qs.filter(scope_kind="member", scope_person_id=person)
    )


def find_snapshot(
    person: uuid.UUID | None, basis: str, as_of: dt.date, version: m.SettingsVersion
) -> m.Snapshot | None:
    found: m.Snapshot | None = (
        snapshot_filter(person, basis, as_of).filter(settings_version=version).first()
    )
    return found


def save_snapshot(
    *,
    person: uuid.UUID | None,
    basis: str,
    as_of: dt.date,
    version: m.SettingsVersion,
    status: str,
    known_weight: Decimal,
    score: Decimal | None,
    display: int | None,
    facts_hash: str,
    computed_at: dt.datetime,
    results: Sequence[dict[str, Any]],
) -> m.Snapshot:
    """Insert once; if another request got there first, return what it stored."""
    try:
        with transaction.atomic():
            snap: m.Snapshot = m.Snapshot.objects.create(
                scope_kind="household" if person is None else "member",
                scope_person_id=person,
                basis=basis,
                as_of=as_of,
                settings_version=version,
                status=status,
                known_weight_pct=known_weight,
                score=score,
                score_display=display,
                facts_hash=facts_hash,
                computed_at=computed_at,
            )
            for row in results:
                inputs = row.pop("inputs")
                result = m.ComponentResult.objects.create(snapshot=snap, **row)
                for position, i in enumerate(inputs, start=1):
                    m.ComponentInput.objects.create(
                        result=result,
                        input_key=i.key,
                        label=i.label,
                        value=i.value,
                        value_unit=i.unit,
                        fact_status=i.fact_status,
                        source_module=i.source_module,
                        source_ref=i.drill_down,
                        as_of=i.as_of,
                        held_by_other=i.held_by_other,
                        position=position,
                    )
        return snap
    except IntegrityError:
        existing = find_snapshot(person, basis, as_of, version)
        assert existing is not None, "the clash came from another snapshot of this scope and date"
        return existing


def outcomes_of(snapshot: m.Snapshot) -> list[Outcome]:
    """Rebuild each component's metric stage from the stored rows (no provider is read)."""
    from pfm.health.domain.types import Reason

    out: list[Outcome] = []
    rows = {r.component_key: r for r in snapshot.results.prefetch_related("inputs").all()}
    for key in ALL_KEYS:
        r = rows[key.value]
        inputs = tuple(
            Input(
                i.input_key,
                i.label,
                i.value,
                i.value_unit,
                i.fact_status,
                i.source_module,
                i.source_ref,
                i.as_of,
                i.held_by_other,
            )
            for i in sorted(r.inputs.all(), key=lambda x: x.position)
        )
        window = (r.window_start, r.window_end) if r.window_start and r.window_end else None
        stale = tuple(
            StaleAccount(
                s["account_id"],
                s["name"],
                dt.date.fromisoformat(s["last_reconciled"]) if s.get("last_reconciled") else None,
            )
            for s in r.stale_accounts
        )
        out.append(
            Outcome(
                key,
                r.metric,
                r.metric_unit,
                Reason(r.unknown_reason) if r.unknown_reason else None,
                inputs,
                tuple(r.notes),
                window,
                stale,
            )
        )
    return out
