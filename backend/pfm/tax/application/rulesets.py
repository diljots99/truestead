"""Rule-set workflow: draft -> check -> owner approval (re-auth enforced by the API) -> publish.

Rule content is shared, immutable reference data. Approval is tenant-owned and tied to the content
hash. No approved rule set means no estimate (FR-020). Drafts are data only: validated against a
strict JSON Schema, never executed."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from django.db import connection, transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock, household_today
from pfm.common.ids import uuid7
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, errors
from pfm.tax.application.present import assessment_label
from pfm.tax.domain.rules import examples, model
from pfm.tax.infrastructure import models as m

OWNER_APPROVED = "owner_approved"
CA_VERIFIED = "owner_approved_ca_verified"


@dataclass(frozen=True)
class Resolved:
    version: m.RuleSetVersion
    rules: model.RuleSet
    approval_state: str


def approval_state(version: m.RuleSetVersion) -> str:
    last = (
        m.Approval.objects.filter(rule_set_version=version).order_by("-approved_at", "-id").first()
    )
    if last is None:
        return "none"
    if last.kind == "revoked":
        return "revoked"
    return (
        CA_VERIFIED
        if m.CaVerification.objects.filter(rule_set_version=version).exists()
        else OWNER_APPROVED
    )


def resolve(financial_year: int) -> Resolved:
    """The newest owner-approved version for the year's assessment year, or NoApprovedRuleSet."""
    for version in m.RuleSetVersion.objects.filter(assessment_year=financial_year + 1).order_by(
        "-version"
    ):
        state = approval_state(version)
        if state in (OWNER_APPROVED, CA_VERIFIED):
            return Resolved(version, model.parse(version.content), state)
    raise errors.NoApprovedRuleSet(
        f"No approved tax rules for assessment year {assessment_label(financial_year)} yet. "
        "Ask your assistant to draft them, then review and approve them under Tax rules.",
        links=[{"rel": "draft", "href": "/api/v1/tax/rule-set-drafts"}],
    )


def resolve_version(version: m.RuleSetVersion) -> Resolved:
    """The exact version a snapshot used, whatever its approval state is now."""
    return Resolved(version, model.parse(version.content), approval_state(version))


def ref_json(r: Resolved) -> dict[str, Any]:
    return {
        "id": str(r.version.id),
        "assessment_year": assessment_label(r.version.assessment_year - 1),
        "version": r.version.version,
        "content_hash": r.version.content_hash,
        "approval_state": r.approval_state,
    }


def year_statuses(today: dt.date) -> list[dict[str, Any]]:
    current = today.year if today.month >= 4 else today.year - 1
    approved_years = {
        v.assessment_year - 1
        for v in m.RuleSetVersion.objects.all()
        if approval_state(v) in (OWNER_APPROVED, CA_VERIFIED)
    }
    others = sorted(approved_years - {current, current - 1}, reverse=True)
    years = [current, current - 1, *others]
    out = []
    for fy in years:
        try:
            r = resolve(fy)
            out.append(
                {
                    "financial_year": fy,
                    "assessment_year": assessment_label(fy),
                    "estimable": True,
                    "rule_set_id": str(r.version.id),
                    "approval_state": r.approval_state,
                    "reason": None,
                }
            )
        except errors.NoApprovedRuleSet:
            out.append(
                {
                    "financial_year": fy,
                    "assessment_year": assessment_label(fy),
                    "estimable": False,
                    "rule_set_id": None,
                    "approval_state": "none",
                    "reason": "No owner-approved tax rules for this year yet.",
                }
            )
    return out


def version_json(v: m.RuleSetVersion, full: bool = False) -> dict[str, Any]:
    state = approval_state(v)
    approval = (
        m.Approval.objects.filter(rule_set_version=v, kind="approved")
        .order_by("-approved_at")
        .first()
    )
    out: dict[str, Any] = {
        "id": str(v.id),
        "assessment_year": assessment_label(v.assessment_year - 1),
        "version": v.version,
        "content_hash": v.content_hash,
        "published_at": v.published_at.isoformat(),
        "change_summary": v.change_summary,
        "approval_state": state,
        "approved_at": approval.approved_at.isoformat() if approval else None,
        "ca_verifications": [
            ca_json(c) for c in m.CaVerification.objects.filter(rule_set_version=v)
        ],
        "sources": v.content.get("sources", {}),
    }
    if full:
        out["content"] = v.content
    return out


def ca_json(c: m.CaVerification) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "rule_set_id": str(c.rule_set_version_id),
        "verifier_name": c.verifier_name,
        "verified_on": c.verified_on.isoformat(),
        "note": c.note,
    }


def get_version(version_id: uuid.UUID) -> m.RuleSetVersion:
    try:
        return m.RuleSetVersion.objects.get(id=version_id)
    except m.RuleSetVersion.DoesNotExist as exc:
        raise errors.NotFound("That rule set does not exist.") from exc


# --- drafts -----------------------------------------------------------------------------------


def draft_json(d: m.RuleSetDraft) -> dict[str, Any]:
    r = d.check_report or {}
    return {
        "id": str(d.id),
        "assessment_year": d.assessment_year,
        "status": d.status,
        "content_hash": d.content_hash,
        "schema_errors": r.get("schema_errors", []),
        "rules_without_source": r.get("rules_without_source", []),
        "examples": r.get("examples", []),
        "passing_note": examples.PASSING_NOTE,
        "published_version_id": str(d.published_version_id) if d.published_version_id else None,
    }


def run_checks(content: Any) -> tuple[str, dict[str, Any]]:
    errs = model.schema_errors(content)
    if errs:
        return "invalid", {"schema_errors": errs}
    parsed = model.parse(content)
    missing = model.rules_without_source(content)
    results = examples.run(parsed)
    report = {
        "schema_errors": [],
        "rules_without_source": missing,
        "examples": [
            {
                "name": r.name,
                "passed": r.passed,
                "differences": [
                    {"field": d.field, "expected": d.expected, "actual": d.actual}
                    for d in r.differences
                ],
            }
            for r in results
        ],
    }
    passed = not missing and bool(results) and all(r.passed for r in results)
    return ("checked_passed" if passed else "checked_failed"), report


def submit_draft(
    actor: Actor, audit: AuditActor, assessment_year: int, content: Any
) -> m.RuleSetDraft:
    access.require_owner(actor)
    if not isinstance(content, dict):
        raise errors.Invalid("The rule set must be a JSON object.")
    status, report = run_checks(content)
    digest = model.content_hash(content) if isinstance(content, dict) else ""
    if status != "invalid" and content.get("assessment_year") != assessment_year:
        status, report = "invalid", {"schema_errors": ["assessment_year does not match the draft."]}
    draft: m.RuleSetDraft = m.RuleSetDraft.objects.create(
        assessment_year=assessment_year,
        content=content,
        submitted_by=str(audit.actor_id),
        status=status,
        check_report=report,
        content_hash=digest,
    )
    auditing.write(
        audit,
        "tax.draft_submitted",
        "tax_rule_set_draft",
        draft.id,
        None,
        {"id": str(draft.id), "status": status, "assessment_year": assessment_year},
    )
    return draft


def recheck(actor: Actor, draft: m.RuleSetDraft) -> m.RuleSetDraft:
    access.require_owner(actor)
    if draft.status in ("published", "withdrawn"):
        raise errors.Invalid("This draft is closed.")
    draft.status, draft.check_report = run_checks(draft.content)
    draft.content_hash = model.content_hash(draft.content)
    draft.save(update_fields=["status", "check_report", "content_hash"])
    return draft


def get_draft(draft_id: uuid.UUID) -> m.RuleSetDraft:
    try:
        draft: m.RuleSetDraft = m.RuleSetDraft.objects.get(id=draft_id)
        return draft
    except m.RuleSetDraft.DoesNotExist as exc:
        raise errors.NotFound("That draft does not exist.") from exc


def withdraw(actor: Actor, draft: m.RuleSetDraft) -> m.RuleSetDraft:
    access.require_owner(actor)
    if draft.status == "published":
        raise errors.Invalid(
            "A published rule set cannot be withdrawn; revoke its approval instead."
        )
    draft.status = "withdrawn"
    draft.save(update_fields=["status"])
    return draft


@transaction.atomic
def approve(
    actor: Actor, audit: AuditActor, draft: m.RuleSetDraft, summary: str = ""
) -> m.RuleSetVersion:
    """Owner approval (re-authentication is enforced by the API layer). Publishes the content as
    the next version through the database function, then records the approval on its hash."""
    access.require_owner(actor)
    if draft.status != "checked_passed" or model.content_hash(draft.content) != draft.content_hash:
        raise errors.ChecksNotPassed("Run the checks again; they must pass on this exact content.")
    existing = m.RuleSetVersion.objects.filter(
        assessment_year=draft.assessment_year, content_hash=draft.content_hash
    ).first()
    if existing is None:
        version_id = uuid7()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT tax_publish_rule_set(%s, %s, %s::jsonb, %s, %s, %s)",
                [
                    str(version_id),
                    draft.assessment_year,
                    model.canonical_json(draft.content),
                    draft.content_hash,
                    summary or "New version",
                    "tax-service",
                ],
            )
        existing = m.RuleSetVersion.objects.get(id=version_id)
    m.Approval.objects.create(
        rule_set_version=existing,
        content_hash=existing.content_hash,
        kind="approved",
        approved_by=str(audit.actor_id),
        approved_at=get_clock().now(),
    )
    draft.status = "published"
    draft.published_version = existing
    draft.save(update_fields=["status", "published_version"])
    auditing.write(
        audit,
        "tax.rule_set_approved",
        "tax_rule_set_version",
        existing.id,
        None,
        {
            "id": str(existing.id),
            "version": existing.version,
            "content_hash": existing.content_hash,
        },
    )
    return existing


def revoke(actor: Actor, audit: AuditActor, version: m.RuleSetVersion) -> m.RuleSetVersion:
    access.require_owner(actor)
    m.Approval.objects.create(
        rule_set_version=version,
        content_hash=version.content_hash,
        kind="revoked",
        approved_by=str(audit.actor_id),
        approved_at=get_clock().now(),
    )
    auditing.write(
        audit,
        "tax.rule_set_revoked",
        "tax_rule_set_version",
        version.id,
        None,
        {"id": str(version.id), "version": version.version},
    )
    return version


def verify_by_ca(
    actor: Actor,
    audit: AuditActor,
    version: m.RuleSetVersion,
    name: str,
    on: dt.date,
    note: str | None,
) -> m.CaVerification:
    access.require_owner(actor)
    if not name.strip():
        raise errors.Invalid("Say who verified the rules.")
    row: m.CaVerification = m.CaVerification.objects.create(
        rule_set_version=version,
        verifier_name=name.strip(),
        verified_on=on,
        note=note,
        recorded_by=str(audit.actor_id),
    )
    auditing.write(
        audit, "tax.ca_verification", "tax_ca_verification", row.id, None, {"id": str(row.id)}
    )
    return row


def _flatten(content: dict[str, Any]) -> dict[str, str]:
    """Rule id -> canonical text, for the 'what changed' diff."""
    out: dict[str, str] = {}
    for rid in model.rule_ids(content):
        head, _, tail = rid.partition(".")
        value: Any = content.get(head)
        if tail:
            if isinstance(value, list):
                value = next((x for x in value if x.get("id") == tail), None)
            elif isinstance(value, dict):
                value = value.get(tail)
        out[rid] = model.canonical_json(value) if value is not None else ""
    return out


def diff(version: m.RuleSetVersion, against: m.RuleSetVersion | None) -> list[dict[str, Any]]:
    base = against or (version.supersedes if version.supersedes_id else None)
    before = _flatten(base.content) if base else {}
    after = _flatten(version.content)
    changes: list[dict[str, Any]] = []
    for rid in sorted(set(before) | set(after)):
        if rid not in before:
            changes.append({"rule_id": rid, "change": "added", "before": None, "after": after[rid]})
        elif rid not in after:
            changes.append(
                {"rule_id": rid, "change": "removed", "before": before[rid], "after": None}
            )
        elif before[rid] != after[rid]:
            changes.append(
                {"rule_id": rid, "change": "changed", "before": before[rid], "after": after[rid]}
            )
    return changes


def newer_approved(version: m.RuleSetVersion) -> Resolved | None:
    for v in m.RuleSetVersion.objects.filter(
        assessment_year=version.assessment_year, version__gt=version.version
    ).order_by("-version"):
        if approval_state(v) in (OWNER_APPROVED, CA_VERIFIED):
            return resolve_version(v)
    return None


def today() -> dt.date:
    return household_today()
