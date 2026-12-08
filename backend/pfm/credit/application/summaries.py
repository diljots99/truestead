"""Owner-only public summaries for other modules (T100; FR-016, OQ-4).

The assistant and the health score get no credit data: these functions return nothing unless the
actor is the household owner, and no assistant tool is registered for them.
"""

from __future__ import annotations

from typing import Any

from pfm.credit.infrastructure.models import BureauReport, CrossCheckFlag
from pfm.identity.application.membership import Actor


def latest_scores(actor: Actor) -> list[dict[str, Any]]:
    if not actor.is_owner:
        return []
    latest: dict[tuple[Any, str], BureauReport] = {}
    for r in BureauReport.objects.filter(state="recorded").order_by("report_date", "id"):
        latest[(r.member_id, r.bureau or "")] = r
    return [
        {
            "member_id": m,
            "bureau": b,
            "report_date": r.report_date,
            "score": r.score,
            "score_status": r.score_status,
        }
        for (m, b), r in sorted(latest.items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))
    ]


def open_flag_counts(actor: Actor) -> dict[str, int]:
    if not actor.is_owner:
        return {}
    counts: dict[str, int] = {}
    for kind in CrossCheckFlag.objects.filter(
        state__in=("open", "acknowledged", "disputed")
    ).values_list("kind", flat=True):
        counts[kind] = counts.get(kind, 0) + 1
    return counts
