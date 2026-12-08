"""Response shapes for the credit API (contracts/openapi.yaml). Money is {amount, currency}."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.credit.application import access, ports, reminders, reports, settings
from pfm.credit.application import flags as flags_app
from pfm.credit.domain import reference
from pfm.credit.infrastructure.models import (
    BureauReport,
    CrossCheckFlag,
    Dispute,
    ReportAccount,
    ReportEnquiry,
    Suggestion,
)
from pfm.credit.infrastructure.readers import synthetic_only
from pfm.identity.application.membership import Actor, Person


def money(value: Decimal | None, currency: str = "INR") -> dict[str, str] | None:
    return None if value is None else {"amount": f"{value:f}", "currency": currency}


def _money_str(value: str | None) -> dict[str, str] | None:
    return None if value is None else {"amount": value, "currency": "INR"}


def score(r: BureauReport) -> dict[str, Any]:
    lo, hi = r.score_min, r.score_max
    if lo is None and r.bureau:
        lo, hi = reference.scale_for(r.bureau)
    return {
        "status": r.score_status,
        "value": r.score if r.score_status == "scored" else None,
        "scale_min": lo,
        "scale_max": hi,
    }


def report(r: BureauReport) -> dict[str, Any]:
    return {
        "id": r.id,
        "member_id": r.member_id,
        "document_id": r.document_id,
        "bureau": r.bureau,
        "report_date": r.report_date,
        "score": score(r),
        "state": r.state,
        "source": r.source,
        "read_method": r.read_method,
        "identity_check": r.identity_check,
        "duplicate_of_id": r.duplicate_of_id,
        "age_days": (reports.today() - r.report_date).days if r.report_date else None,
    }


def report_detail(r: BureauReport) -> dict[str, Any]:
    s = r.summary or {}
    live = CrossCheckFlag.objects.filter(report=r).exclude(state="cleared")
    counts: dict[str, int] = {}
    for kind in live.values_list("kind", flat=True):
        counts[kind] = counts.get(kind, 0) + 1
    covered = ports.covered_kinds()
    uncovered = sorted(
        {
            a.platform_kind or "unmapped"
            for a in r.accounts.all()
            if (a.platform_kind is None and not covered)
            or (a.platform_kind and a.platform_kind not in covered)
        }
    )
    out = report(r)
    out.update(
        {
            "summary": {
                "account_count": s.get("account_count", 0),
                "active_account_count": s.get("active_account_count"),
                "closed_account_count": s.get("closed_account_count"),
                "enquiry_count": s.get("enquiry_count", 0),
                "total_sanctioned": _money_str(s.get("total_sanctioned")),
                "total_balance": _money_str(s.get("total_balance")),
                "total_overdue": _money_str(s.get("total_overdue")),
            },
            "reading_check": r.check_result or {"passed": False, "comparisons": []},
            "unknown_account_count": r.unknown_account_count,
            "possible_match_count": r.possible_match_count,
            "flag_counts": counts,
            "cross_check_providers": r.cross_check_providers,
            "cross_check_done": r.cross_check_done,
            "uncovered_kinds": uncovered,
            "synthetic_only": bool(r.bureau and synthetic_only(r.bureau)),
        }
    )
    return out


def _ref(ref: dict[str, Any] | None) -> dict[str, Any] | None:
    return {"kind": ref["kind"], "id": ref["id"]} if ref else None


def account(a: ReportAccount) -> dict[str, Any]:
    cur = a.currency
    guarantee = (
        "A guarantee is not your debt unless it is called." if a.ownership == "guarantor" else None
    )
    return {
        "id": a.id,
        "lender_name": a.lender_name,
        "lender_institution_code": a.lender_institution_code,
        "bureau_account_type": a.bureau_account_type,
        "platform_kind": a.platform_kind,
        "ownership": a.ownership,
        "number_masked": a.number_masked,
        "open_date": a.open_date,
        "close_date": a.close_date,
        "sanctioned_amount": money(a.sanctioned_amount, cur),
        "credit_limit": money(a.credit_limit, cur),
        "current_balance": money(a.current_balance, cur),
        "overdue_amount": money(a.overdue_amount, cur),
        "bureau_status": a.bureau_status,
        "status_class": a.status_class,
        "match_state": a.match_state,
        "matched_record": _ref(a.matched_record_ref),
        "decision_source": a.match_decision_source,
        "guarantee_note": guarantee,
        "open_flag_count": CrossCheckFlag.objects.filter(report_account_id=a.id)
        .exclude(state__in=("cleared", "dismissed", "resolved"))
        .count(),
    }


def account_detail(a: ReportAccount, platform: dict[str, Any] | None) -> dict[str, Any]:
    out = account(a)
    flag_months = {
        f.subject_key.split(":", 1)[1]: f.details.get("platform")
        for f in CrossCheckFlag.objects.filter(report_account_id=a.id, kind="late_payment")
    }
    out["payment_history"] = [
        {
            "month": f"{m.month.year:04d}-{m.month.month:02d}",
            "days_past_due": m.days_past_due,
            "status_code": m.status_code,
            "class": m.month_class,
            "platform_status": flag_months.get(f"{m.month.year:04d}-{m.month.month:02d}"),
        }
        for m in a.months.order_by("month")
    ]
    out["match_evidence"] = (a.match_evidence or {}).get("points", [])
    out["platform_comparison"] = platform
    return out


def platform_comparison(a: ReportAccount) -> dict[str, Any] | None:
    flag = (
        CrossCheckFlag.objects.filter(report_account_id=a.id, kind="balance_difference")
        .exclude(state="cleared")
        .first()
    )
    if not a.matched_record_ref:
        return None
    if flag is None:
        return {
            "platform_outstanding": None,
            "platform_outstanding_status": "Unknown",
            "difference": None,
            "reporting_delay_note": False,
        }
    d = flag.details
    return {
        "platform_outstanding": _money_str(d["platform_balance"]),
        "platform_outstanding_status": "Derived",
        "difference": _money_str(d["difference"]),
        "reporting_delay_note": bool(d.get("reporting_delay_note")),
    }


def enquiry(e: ReportEnquiry) -> dict[str, Any]:
    d = Dispute.objects.filter(enquiry_id=e.id).first()
    return {
        "id": e.id,
        "report_id": e.report_id,
        "enquiry_date": e.enquiry_date,
        "lender_name": e.lender_name,
        "purpose": e.purpose,
        "amount": money(e.amount),
        "recognised": e.recognised,
        "dispute_id": d.id if d else None,
    }


def flag(f: CrossCheckFlag) -> dict[str, Any]:
    d = Dispute.objects.filter(flag_id=f.id).first()
    details = {
        k: (
            {"amount": v, "currency": "INR"}
            if k in ("report_balance", "platform_balance", "difference", "overdue")
            and v is not None
            else v
        )
        for k, v in f.details.items()
    }
    return {
        "id": f.id,
        "report_id": f.report_id,
        "member_id": f.member_id,
        "kind": f.kind,
        "severity": f.severity,
        "state": f.state,
        "cleared_reason": f.cleared_reason,
        "report_account_id": f.report_account_id,
        "enquiry_id": f.enquiry_id,
        "platform_record": _ref(f.platform_record_ref),
        "details": details,
        "dispute_id": d.id if d else None,
    }


def dispute(d: Dispute) -> dict[str, Any]:
    from pfm.documents.application import links

    docs = [uuid.UUID(x["document_id"]) for x in links.for_target("credit_dispute", d.id)]
    return {
        "id": d.id,
        "member_id": d.member_id,
        "bureau": d.bureau,
        "flag_id": d.flag_id,
        "enquiry_id": d.enquiry_id,
        "report_account_id": d.report_account_id,
        "raised_on": d.raised_on,
        "reference": d.reference,
        "status": d.status,
        "resolved_on": d.resolved_on,
        "resolution_suggested_by_report_id": d.resolution_suggested_by_report_id,
        "notes": d.notes,
        "document_ids": docs,
        "last_reviewed_on": d.last_reviewed_on,
    }


def suggestion(s: Suggestion) -> dict[str, Any]:
    tpl = reference.templates().get(s.rule_id, {})
    return {
        "id": s.id,
        "member_id": s.member_id,
        "rule_id": s.rule_id,
        "rule_version": s.rule_version,
        "rule_description": tpl.get("description", ""),
        "facts": s.facts,
        "text": s.text,
        "linked_flag_id": s.linked_flag_id,
        "linked_record": _ref(s.linked_record_ref),
        "state": s.state,
    }


def settings_view() -> dict[str, Any]:
    out = settings.snapshot()
    out["balance_difference_tolerance"] = {
        "amount": out["balance_difference_tolerance"],
        "currency": "INR",
    }
    return out


def overview(actor: Actor) -> dict[str, Any]:
    members = []
    visible = access.visible_member_ids(actor)
    names = {p.id: p.display_name for p in Person.objects.filter(id__in=visible)}
    for member_id in sorted(visible, key=lambda m: names[m]):
        latest: dict[str, BureauReport] = {}
        for r in BureauReport.objects.filter(member_id=member_id, state="recorded").order_by(
            "report_date", "id"
        ):
            latest[r.bureau or ""] = r
        counts: dict[str, int] = {}
        for kind in CrossCheckFlag.objects.filter(
            member_id=member_id, state__in=flags_app.LIVE
        ).values_list("kind", flat=True):
            counts[kind] = counts.get(kind, 0) + 1
        members.append(
            {
                "member_id": member_id,
                "display_name": names[member_id],
                "latest": [
                    {
                        "bureau": r.bureau,
                        "report_id": r.id,
                        "report_date": r.report_date,
                        "score": score(r),
                        "age_days": (reports.today() - (r.report_date or reports.today())).days,
                    }
                    for r in latest.values()
                ],
                "open_flags_by_kind": counts,
                "open_disputes": Dispute.objects.filter(member_id=member_id, status="open").count(),
                "reports_in_review": BureauReport.objects.filter(
                    member_id=member_id, state="needs_review"
                ).count(),
                "next_refresh_due": reminders.next_refresh_due(member_id),
            }
        )
    return {"members": members}


def date_or_none(v: Any) -> dt.date | None:
    return v if isinstance(v, dt.date) else None
