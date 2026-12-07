"""Report accounts: link, not-mine, expected-absent, candidates, prefill, bureau comparison
(T048, T116; research R8, R18, R24). Credit never writes a platform record (Principle VII)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.credit.application import access, crosscheck, disputes, errors, ports, settings
from pfm.credit.domain import lenders
from pfm.credit.domain.matching import Candidate
from pfm.credit.infrastructure.models import (
    AccountLink,
    BureauReport,
    CrossCheckFlag,
    ReportAccount,
)
from pfm.identity.application.membership import Actor

FEATURE_FOR_KIND = {
    "credit_card": "cards",
    "credit_line": "cards",
    "home_loan": "loans",
    "personal_loan": "loans",
    "vehicle_loan": "loans",
    "education_loan": "loans",
    "gold_loan": "loans",
    "consumer_loan": "loans",
}


def get(actor: Actor, account_id: uuid.UUID) -> ReportAccount:
    row: ReportAccount | None = (
        ReportAccount.objects.select_related("report").filter(id=account_id).first()
    )
    if row is None or not access.can_view_member(actor, row.report.member_id):
        raise errors.NotFound("No such account.")
    return row


def pool(member_id: uuid.UUID) -> list[Candidate]:
    return [c for p in ports.get_ports().providers for c in p.list_candidates(member_id)]


def view(actor: Actor, report: BureauReport, match_state: str | None = None) -> dict[str, Any]:
    qs = report.accounts.order_by("position")
    rows = list(qs.filter(match_state=match_state) if match_state else qs)
    rank = {"unknown": 0, "possible_match": 1, "matched": 2, "not_applicable": 3}
    rows.sort(key=lambda a: (rank[a.match_state], a.position))
    cfg = settings.get()
    accounts = list(report.accounts.order_by("position"))
    absent, missing = crosscheck.split_not_on_report(report, accounts, pool(report.member_id), cfg)
    not_on = [
        {
            "record": {"kind": c.kind, "id": c.id},
            "display_name": c.display_name,
            "expectation": "expected_absent",
            "reason": "This kind of account is not normally reported to bureaus.",
        }
        for c in absent
    ] + [
        {
            "record": {"kind": c.kind, "id": c.id},
            "display_name": c.display_name,
            "expectation": "missing_from_report",
            "reason": None,
        }
        for c in missing
    ]
    return {
        "accounts": [a for a in rows if a.ownership != "guarantor"],
        "guarantee_obligations": [a for a in rows if a.ownership == "guarantor"],
        "not_on_report": not_on,
    }


def candidates(actor: Actor, account_id: uuid.UUID) -> list[Candidate]:
    acct = get(actor, account_id)
    return pool(acct.report.member_id)


def _decide(acct: ReportAccount, decision: str, ref: dict[str, str] | None, who: str) -> None:
    now = get_clock().now()
    AccountLink.objects.filter(
        member_id=acct.report.member_id, tradeline_key=acct.tradeline_key, active=True
    ).update(active=False)
    AccountLink.objects.create(
        member_id=acct.report.member_id,
        tradeline_key=acct.tradeline_key,
        decision=decision,
        platform_record_ref=ref,
        decided_at=now,
        decided_by=who,
    )
    ReportAccount.objects.filter(id=acct.id).update(match_decision_source="owner")
    acct.match_decision_source = "owner"


@transaction.atomic
def link_record(
    audit: AuditActor, account_id: uuid.UUID, ref: dict[str, str], *, remember_alias: bool = False
) -> ReportAccount:
    """Link a report account to a platform record and recompute flags. Owning features call this
    after they save a record made from a prefill (assumption A4)."""
    acct: ReportAccount = ReportAccount.objects.select_related("report").get(id=account_id)
    previous = AccountLink.objects.filter(
        member_id=acct.report.member_id, tradeline_key=acct.tradeline_key, active=True
    ).first()
    _decide(acct, "linked", ref, audit.actor_id)
    record_audit(
        audit,
        "credit.account.linked",
        "credit_report_account",
        acct.id,
        before={"decision": previous.decision if previous else None},
        after={"decision": "linked", "record": ref},
    )
    if remember_alias:
        match = next(
            (c for c in pool(acct.report.member_id) if (c.kind, c.id) == (ref["kind"], ref["id"])),
            None,
        )
        if match is not None and match.institution_code:
            settings.add_alias(audit, acct.lender_name, match.institution_code)
    crosscheck.run(acct.report, audit)
    acct.refresh_from_db()
    return acct


def link(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    ref: dict[str, str],
    remember_alias: bool,
) -> ReportAccount:
    acct = get(actor, account_id)
    if acct.report.state != "recorded":
        raise errors.Conflict("Only an account on a recorded report can be linked.")
    if (ref["kind"], ref["id"]) not in {(c.kind, c.id) for c in pool(acct.report.member_id)}:
        raise errors.Invalid("That record is not one of this member's platform records.")
    return link_record(audit, acct.id, ref, remember_alias=remember_alias)


@transaction.atomic
def not_mine(actor: Actor, audit: AuditActor, account_id: uuid.UUID, fields: dict[str, Any]) -> Any:
    acct = get(actor, account_id)
    _decide(acct, "not_mine", None, audit.actor_id)
    record_audit(
        audit,
        "credit.account.not_mine",
        "credit_report_account",
        acct.id,
        after={"decision": "not_mine"},
    )
    CrossCheckFlag.objects.filter(
        report=acct.report, kind="unknown_account", subject_key=bytes(acct.tradeline_key).hex()
    ).update(
        state="disputed", state_changed_at=get_clock().now(), state_changed_by=str(actor.user_id)
    )
    dispute = disputes.create(
        actor, audit, {**fields, "bureau": acct.report.bureau, "report_account_id": acct.id}
    )
    return dispute


@transaction.atomic
def expected_absent(actor: Actor, audit: AuditActor, account_id: uuid.UUID) -> ReportAccount:
    acct = get(actor, account_id)
    _decide(acct, "expected_absent", None, audit.actor_id)
    record_audit(
        audit,
        "credit.account.expected_absent",
        "credit_report_account",
        acct.id,
        after={"decision": "expected_absent"},
    )
    crosscheck.run(acct.report, audit)
    acct.refresh_from_db()
    return acct


def prefill(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    acct = get(actor, account_id)
    kind = acct.platform_kind or "other"
    amount = acct.credit_limit if acct.revolving and acct.credit_limit else acct.sanctioned_amount

    def money(v: Decimal | None) -> dict[str, str] | None:
        return None if v is None else {"amount": f"{v:f}", "currency": acct.currency}

    return {
        "target_feature": FEATURE_FOR_KIND.get(kind, "accounts"),
        "kind": kind,
        "institution_code": lenders.resolve(acct.lender_name, settings.household_aliases()),
        "last4": acct.number_last4,
        "open_date": acct.open_date,
        "sanctioned_amount_or_limit": money(amount),
        "outstanding": money(acct.current_balance),
        "outstanding_status": "Derived",
        "outstanding_as_of": acct.date_reported or acct.report.report_date,
        "provenance": {
            "document_id": acct.report.document_id,
            "report_id": acct.report_id,
            "report_account_id": acct.id,
        },
    }


def bureau_comparison(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    acct = get(actor, account_id)
    ref = acct.matched_record_ref
    if not ref:
        raise errors.NotFound(
            "This account is not linked to a platform record yet, so there is nothing to compare."
        )
    latest: dict[str, BureauReport] = {}
    for r in BureauReport.objects.filter(
        member_id=acct.report.member_id, state="recorded"
    ).order_by("report_date", "id"):
        latest[r.bureau or ""] = r
    entries: list[dict[str, Any]] = []
    for r in latest.values():
        for a in r.accounts.filter(matched_record_ref=ref):
            last = a.months.order_by("-month").first()
            entries.append(
                {
                    "bureau": r.bureau,
                    "report_id": r.id,
                    "report_date": r.report_date,
                    "report_account_id": a.id,
                    "current_balance": a.current_balance,
                    "credit_limit": a.credit_limit,
                    "status_class": a.status_class,
                    "latest_payment_class": last.month_class if last else None,
                }
            )
    differing = [
        f
        for f in ("current_balance", "credit_limit", "status_class", "latest_payment_class")
        if len({str(e[f]) for e in entries}) > 1
    ]
    return {"record": ref, "entries": entries, "differing_fields": differing}
