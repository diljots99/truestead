"""Drill-down: from a line's descriptor to the entries behind it, paginated with a total (T030)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor
from pfm.ledger.application import report_queries as rq
from pfm.ledger.application.visibility import get_visibility
from pfm.reporting.application.reports import check_scope
from pfm.reporting.domain.formatting import money_string
from pfm.reporting.domain.model import DrillDescriptor, ParamsError

MAX_PAGE = 200


def resolve(
    actor: Actor, descriptor: DrillDescriptor, offset: int = 0, limit: int = 50
) -> dict[str, Any]:
    """The posted lines behind one figure. A member sees only lines on accounts they can see."""
    from pfm.common.problems import NotVisible

    check_scope(actor, ReportScope.of(descriptor))
    if descriptor.kind not in ("entries", "accounts", "valuations"):
        raise ParamsError("That figure can't be opened.")
    limit = max(1, min(limit, MAX_PAGE))
    if descriptor.kind == "valuations":
        return {
            "items": [],
            "total": money_string(Decimal(0)),
            "count": 0,
            "offset": offset,
            "next_offset": None,
        }
    cutoff = descriptor.tag_cutoff or get_clock().now()
    end = descriptor.end or descriptor.as_of
    start = descriptor.start if descriptor.kind == "entries" else None
    visible = get_visibility().visible_ids(actor)
    if visible is not None and any(a not in visible for a in descriptor.account_ids):
        raise NotVisible("No such account.")
    page, count, total = rq.lines_for_drill_down(
        account_ids=list(descriptor.account_ids) or None,
        category_ids=list(descriptor.category_ids) or None,
        start=start,
        end=end,
        cutoff=cutoff,
        offset=offset,
        limit=limit,
        visible_accounts=visible,
    )
    items = [
        {
            "entry_id": str(ln.entry_id),
            "date": ln.entry.entry_date.isoformat(),
            "description": ln.entry.description,
            "account": ln.ledger_account.name,
            "side": ln.side,
            "amount": money_string(ln.amount),
            "currency": ln.currency,
        }
        for ln in page
    ]
    nxt = offset + limit if offset + limit < count else None
    return {
        "items": items,
        "total": money_string(total),
        "count": count,
        "offset": offset,
        "next_offset": nxt,
    }


class ReportScope:
    """Adapter so `check_scope` can be reused for a descriptor's scope."""

    @staticmethod
    def of(descriptor: DrillDescriptor) -> Any:
        from pfm.reporting.domain.model import ReportParams, ReportType
        from pfm.reporting.domain.periods import resolve as resolve_period

        anchor = descriptor.end or descriptor.as_of or get_clock().now().date()
        return ReportParams(
            ReportType.TRIAL_BALANCE, resolve_period("month", anchor), scope=descriptor.scope
        )
