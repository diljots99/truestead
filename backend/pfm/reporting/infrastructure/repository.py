"""Tenant-scoped storage of frozen reports (T020). The row is a labelled copy, never a second home
for the figures: the source index keeps entry ids, not amounts."""

from __future__ import annotations

import json
import uuid
import zlib
from typing import Any

from pfm.reporting.infrastructure.models import GeneratedReport


def pack_index(index: dict[str, list[str]]) -> bytes:
    return zlib.compress(json.dumps(index, sort_keys=True, separators=(",", ":")).encode())


def unpack_index(blob: bytes | memoryview | None) -> dict[str, list[str]]:
    if not blob:
        return {}
    data: dict[str, list[str]] = json.loads(zlib.decompress(bytes(blob)))
    return data


def store(generated: Any, user_id: str, *, saved: bool, name: str | None) -> GeneratedReport:
    stamp = generated.stamp
    row: GeneratedReport = GeneratedReport.objects.create(
        name=name,
        params=generated.params.to_json(),
        generated_at=stamp.generated_at,
        generated_by=user_id,
        data_state=stamp.data_state,
        to_date=stamp.to_date,
        incomplete=stamp.incomplete,
        valuation_dates=stamp.valuation_dates,
        checks=[c.to_json() for c in generated.checks],
        result=generated.result,
        result_hash=stamp.result_hash,
        source_index=pack_index(generated.source_index),
        saved=saved,
    )
    return row


def get(report_id: uuid.UUID) -> GeneratedReport | None:
    report: GeneratedReport | None = GeneratedReport.objects.filter(
        id=report_id, removed_at__isnull=True
    ).first()
    return report


def saved_reports() -> Any:
    return GeneratedReport.objects.filter(saved=True, removed_at__isnull=True).order_by(
        "-generated_at"
    )
