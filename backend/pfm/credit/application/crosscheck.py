"""The cross-check service (research R6, R8, R9): match every report account against the platform,
persist the result, derive and upsert the flags, and keep the counts the screen needs on the report.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from django.db import transaction

from pfm.audit.application.services import SYSTEM, AuditActor
from pfm.credit.application import errors, flags, settings
from pfm.credit.application.ports import covered_kinds, get_ports
from pfm.credit.domain import flags as flag_rules
from pfm.credit.domain import lenders
from pfm.credit.domain.matching import AccountFacts, Candidate, match_account
from pfm.credit.infrastructure.models import (
    AccountLink,
    BureauReport,
    CrossCheckFlag,
    ReportAccount,
    ReportEnquiry,
)


@dataclass(frozen=True)
class Recheck:
    flags_created: int
    flags_cleared: int
    flags_unchanged: int


def _facts(acct: ReportAccount, aliases: dict[str, str]) -> AccountFacts:
    return AccountFacts(
        institution_code=lenders.resolve(acct.lender_name, aliases),
        platform_kind=acct.platform_kind,
        last4=acct.number_last4,
        open_date=acct.open_date,
        amount=acct.credit_limit
        if acct.revolving and acct.credit_limit
        else acct.sanctioned_amount,
        closed=acct.status_class == "closed" or acct.close_date is not None,
    )


def _evidence(result: Any) -> dict[str, Any]:
    return {
        "points": [e.as_json() for e in result.evidence],
        "candidates": [
            {"kind": c.kind, "id": c.id, "display_name": c.display_name} for c in result.candidates
        ],
        "dataset_versions": {
            "lender_aliases": "lender_aliases_v1",
            "credit_type_map": "credit_type_map_v1",
        },
    }


def _apply_decisions(
    report: BureauReport,
    accounts: list[ReportAccount],
    candidates: list[Candidate],
    aliases: dict[str, str],
) -> set[str]:
    """Set each account's match state. Returns keys the owner called 'not mine'."""
    links = {
        bytes(link.tradeline_key): link
        for link in AccountLink.objects.filter(member_id=report.member_id, active=True)
    }
    not_mine: set[str] = set()
    for acct in accounts:
        link = links.get(bytes(acct.tradeline_key))
        owner = acct.match_decision_source == "owner"
        if link is not None and link.decision == "linked":
            state, ref, source = (
                "matched",
                link.platform_record_ref,
                "owner" if owner else "carried",
            )
            evidence: dict[str, Any] = {"points": [], "candidates": [], "decision": "linked"}
        elif link is not None and link.decision == "expected_absent":
            state, ref, source = "not_applicable", None, "owner" if owner else "carried"
            evidence = {"points": [], "candidates": [], "decision": "expected_absent"}
        else:
            if link is not None:  # not mine: it stays unknown, and its flag starts as disputed
                not_mine.add(bytes(acct.tradeline_key).hex())
            result = match_account(_facts(acct, aliases), candidates)
            state, source = (
                result.state,
                "auto" if link is None else ("owner" if owner else "carried"),
            )
            ref = (
                {"kind": result.candidate.kind, "id": result.candidate.id}
                if result.candidate
                else None
            )
            evidence = _evidence(result)
        if (acct.match_state, acct.matched_record_ref, acct.match_decision_source) != (
            state,
            ref,
            source,
        ) or acct.match_evidence != evidence:
            acct.match_state, acct.matched_record_ref, acct.match_decision_source = (
                state,
                ref,
                source,
            )
            acct.match_evidence = evidence
            acct.save(
                update_fields=[
                    "match_state",
                    "matched_record_ref",
                    "match_decision_source",
                    "match_evidence",
                ]
            )
    return not_mine


def _platform_view(
    acct: ReportAccount,
    report_date: dt.date,
    by_id: dict[tuple[str, str], Candidate],
    provider_for: dict[tuple[str, str], Any],
) -> flag_rules.PlatformView | None:
    ref = acct.matched_record_ref
    if not ref:
        return None
    kind, rid = ref["kind"], ref["id"]
    provider = provider_for.get((kind, rid))
    cand = by_id.get((kind, rid))
    outstanding = provider.outstanding_as_of(kind, rid, report_date) if provider else None
    status = {}
    if provider:
        for m in acct.months.all():
            if m.month_class in ("late", "adverse") and (m.days_past_due or 0) > 0:
                s = provider.payment_status(kind, rid, m.month)
                if s:
                    status[flag_rules.month_label(m.month)] = s
    return flag_rules.PlatformView(
        record={"kind": kind, "id": rid},
        outstanding=outstanding,
        closed=bool(cand and cand.closed),
        close_date=cand.close_date if cand else None,
        month_status=status,
    )


def split_not_on_report(
    report: BureauReport, accounts: list[ReportAccount], candidates: list[Candidate], cfg: Any
) -> tuple[list[Candidate], list[Candidate]]:
    """Platform records that are not on the report: (expected absent, missing from report)."""
    linked = {
        (a.matched_record_ref["kind"], a.matched_record_ref["id"])
        for a in accounts
        if a.matched_record_ref
    }
    absent: list[Candidate] = []
    missing: list[Candidate] = []
    for c in candidates:
        if (c.kind, c.id) in linked or c.closed:
            continue
        if c.platform_kind in cfg.non_reporting_kinds:
            absent.append(c)
        elif (
            c.open_date
            and report.report_date
            and (report.report_date - c.open_date).days <= cfg.closed_open_delay_days
        ):
            continue  # too new for a bureau to carry yet
        else:
            missing.append(c)
    return absent, missing


def build_view(
    report: BureauReport, candidates: list[Candidate], provider_for: dict[tuple[str, str], Any]
) -> tuple[flag_rules.ReportView, dict[str, uuid.UUID], dict[str, uuid.UUID]]:
    cfg = settings.get()
    by_id = {(c.kind, c.id): c for c in candidates}
    covered = covered_kinds()
    accounts = list(
        report.accounts.select_related("report").prefetch_related("months").order_by("position")
    )
    views: list[flag_rules.AccountView] = []
    account_ids: dict[str, uuid.UUID] = {}
    for a in accounts:
        key = bytes(a.tradeline_key).hex()
        account_ids[key] = a.id
        views.append(
            flag_rules.AccountView(
                key=key,
                lender_name=a.lender_name,
                ownership=a.ownership,
                match_state=a.match_state,
                status_class=a.status_class,
                adverse_label=a.adverse_label,
                bureau_status=a.bureau_status,
                close_date=a.close_date,
                date_reported=a.date_reported,
                current_balance=a.current_balance,
                overdue_amount=a.overdue_amount,
                months=tuple(
                    flag_rules.MonthView(m.month, m.days_past_due, m.status_code, m.month_class)
                    for m in a.months.all()
                ),
                platform=_platform_view(a, report.report_date, by_id, provider_for)
                if report.report_date
                else None,
                account_type=a.bureau_account_type,
                open_date=a.open_date,
                coverage_gap=(not covered)
                if a.platform_kind is None
                else a.platform_kind not in covered,
            )
        )
    enquiries = list(ReportEnquiry.objects.filter(report=report))
    enquiry_ids = {bytes(e.enquiry_key).hex(): e.id for e in enquiries}
    _absent, missing_c = split_not_on_report(report, accounts, candidates, cfg)
    missing = [
        flag_rules.MissingView({"kind": c.kind, "id": c.id}, c.display_name) for c in missing_c
    ]
    view = flag_rules.ReportView(
        report_date=report.report_date or dt.date(1970, 1, 1),
        identity_check=report.identity_check,
        accounts=tuple(views),
        enquiries=tuple(
            flag_rules.EnquiryView(
                bytes(e.enquiry_key).hex(), e.lender_name, e.enquiry_date, e.recognised, e.purpose
            )
            for e in enquiries
        ),
        missing=tuple(missing),
    )
    return view, account_ids, enquiry_ids


@transaction.atomic
def run(report: BureauReport, audit: AuditActor = SYSTEM) -> Recheck:
    """Cross-check a recorded report and refresh its flags (idempotent)."""
    if report.state != "recorded":
        raise errors.Conflict("Only a recorded report can be cross-checked.")
    ports = get_ports()
    aliases = settings.household_aliases()
    candidates: list[Candidate] = []
    provider_for: dict[tuple[str, str], Any] = {}
    for p in ports.providers:
        for c in p.list_candidates(report.member_id):
            candidates.append(c)
            provider_for[(c.kind, c.id)] = p
    accounts = list(report.accounts.order_by("position"))
    not_mine = _apply_decisions(report, accounts, candidates, aliases)
    view, account_ids, enquiry_ids = build_view(report, candidates, provider_for)
    cfg = settings.get()
    specs = flag_rules.derive_flags(
        view,
        flag_rules.FlagSettings(
            cfg.balance_difference_tolerance, cfg.closed_open_delay_days, cfg.rule_switches
        ),
    )
    result = flags.upsert(report, specs, account_ids, enquiry_ids, not_mine, audit)
    live = CrossCheckFlag.objects.filter(report=report).exclude(state="cleared")
    report.cross_check_done = True
    report.cross_check_providers = [p.name for p in ports.providers]
    report.unknown_account_count = live.filter(kind="unknown_account").count()
    report.possible_match_count = live.filter(kind="possible_match_unconfirmed").count()
    report.save(
        update_fields=[
            "cross_check_done",
            "cross_check_providers",
            "unknown_account_count",
            "possible_match_count",
        ]
    )
    return Recheck(result.created, result.cleared, result.unchanged)


def recheck(report_id: uuid.UUID, audit: AuditActor = SYSTEM) -> Recheck:
    report: BureauReport | None = BureauReport.objects.filter(id=report_id).first()
    if report is None:
        raise errors.NotFound("No such report.")
    return run(report, audit)
