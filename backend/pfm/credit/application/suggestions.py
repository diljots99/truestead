"""Suggestions service (T065): generate per report, dismissal audited, re-open on changed facts."""

from __future__ import annotations

import datetime as dt
import uuid

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.credit.application import access, errors, ports, settings
from pfm.credit.domain import reference
from pfm.credit.domain import suggestions as rules
from pfm.credit.infrastructure.models import BureauReport, CrossCheckFlag, Dispute, Suggestion
from pfm.identity.application.membership import Actor


def _today() -> dt.date:
    from pfm.credit.application.reports import today

    return today()


def inputs_for(report: BureauReport) -> rules.SuggestionInputs:
    cfg = settings.get()
    report_date = report.report_date
    assert report_date is not None
    revolving = []
    statement_for = {}
    for p in ports.get_ports().providers:
        statement_for[p.name] = p
    for a in report.accounts.filter(revolving=True):
        if a.current_balance is None or not a.credit_limit:
            continue
        record = a.matched_record_ref
        stmt = None
        if record:
            for p in ports.get_ports().providers:
                stmt = p.next_statement_date(record["id"], report_date) or stmt
        revolving.append(
            rules.RevolvingAccount(
                key=bytes(a.tradeline_key).hex(),
                lender_name=a.lender_name,
                balance=a.current_balance,
                limit=a.credit_limit,
                source=f"report row {a.id}",
                statement_date=stmt,
                record=record,
            )
        )
    flags = tuple(
        rules.FlagFact(str(f.id), f.kind, f.subject_key, f.details, f.state)
        for f in CrossCheckFlag.objects.filter(report=report)
    )
    disputes = tuple(
        rules.OpenDispute(str(d.id), d.bureau, d.raised_on, d.last_reviewed_on)
        for d in Dispute.objects.filter(member_id=report.member_id, status="open")
    )
    return rules.SuggestionInputs(
        bureau=report.bureau or "",
        report_date=report_date,
        today=_today(),
        report_id=str(report.id),
        revolving=tuple(revolving),
        flags=flags,
        disputes=disputes,
        utilisation_threshold=cfg.utilisation_threshold,
        dispute_review_interval_days=cfg.dispute_review_interval_days,
        refresh_interval_months=settings.refresh_months(report.member_id),
        rule_switches=cfg.rule_switches,
    )


@transaction.atomic
def generate(report: BureauReport) -> int:
    """Create the suggestions the report's facts support; returns how many are new."""
    if report.state != "recorded" or report.report_date is None:
        return 0
    created = 0
    specs = rules.derive_suggestions(inputs_for(report))
    for s in specs:
        _row, new = Suggestion.objects.get_or_create(
            member_id=report.member_id,
            rule_id=s.rule_id,
            subject_key=s.subject_key,
            facts_hash=s.facts_hash,
            defaults=dict(
                rule_version=s.rule_version,
                dataset_version=reference.DATASET_VERSIONS["templates"],
                report_id=report.id,
                facts=list(s.facts),
                text=s.text,
                linked_flag_id=uuid.UUID(s.flag_key) if s.flag_key else None,
                linked_record_ref=s.record,
            ),
        )
        created += int(new)
    return created


def list_for(
    actor: Actor, *, member_id: uuid.UUID | None = None, state: str | None = None
) -> list[Suggestion]:
    qs = Suggestion.objects.filter(member_id__in=access.visible_member_ids(actor))
    if member_id:
        qs = qs.filter(member_id=member_id)
    latest: dict[tuple[uuid.UUID, str, str], Suggestion] = {}
    for row in qs.order_by("id"):  # ids are time-ordered, so the last row per subject is current
        latest[(row.member_id, row.rule_id, row.subject_key)] = row
    wanted = state or "shown"
    return sorted(
        (r for r in latest.values() if r.state == wanted),
        key=lambda r: (r.rule_id, r.subject_key, r.id),
    )


@transaction.atomic
def set_state(actor: Actor, audit: AuditActor, suggestion_id: uuid.UUID, state: str) -> Suggestion:
    row: Suggestion | None = Suggestion.objects.filter(id=suggestion_id).first()
    if row is None or not access.can_view_member(actor, row.member_id):
        raise errors.NotFound("No such suggestion.")
    if state not in ("dismissed", "done", "shown"):
        raise errors.Invalid("A suggestion can be dismissed, marked done or shown again.")
    before = row.state
    row.state, row.state_changed_at, row.state_changed_by = (
        state,
        get_clock().now(),
        str(actor.user_id),
    )
    row.save()
    record_audit(
        audit,
        "credit.suggestion.state_changed",
        "credit_suggestion",
        row.id,
        before={"state": before},
        after={"state": state, "rule_id": row.rule_id},
    )
    return row
