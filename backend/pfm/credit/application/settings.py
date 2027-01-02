"""Credit settings and household lender aliases (T066). Every change is audited (FR-015)."""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.credit.application import access, errors
from pfm.credit.domain import lenders
from pfm.credit.domain.flags import KINDS
from pfm.credit.infrastructure.models import CreditMemberSetting, CreditSetting, LenderAlias
from pfm.identity.application.membership import Actor

DEFAULT_NON_REPORTING = ["private_loan", "loan_to_individual", "deposit_account"]
RULES = (
    *KINDS,
    "high_utilisation",
    "review_adverse_or_late",
    "follow_up_open_dispute",
    "report_refresh_overdue",
    "dispute_unknown_account",
    "dispute_unrecognised_enquiry",
    "check_balance_difference",
)


def get() -> CreditSetting:
    row: CreditSetting | None = CreditSetting.objects.first()
    if row is None:
        row = CreditSetting.objects.create(non_reporting_kinds=list(DEFAULT_NON_REPORTING))
        row.refresh_from_db()
    return row


def refresh_months(member_id: uuid.UUID) -> int:
    row = CreditMemberSetting.objects.filter(member_id=member_id).first()
    return row.refresh_interval_months if row else 3


def snapshot() -> dict[str, Any]:
    s = get()
    return {
        "utilisation_threshold": f"{s.utilisation_threshold:f}",
        "balance_difference_tolerance": f"{s.balance_difference_tolerance:f}",
        "closed_open_delay_days": s.closed_open_delay_days,
        "dispute_review_interval_days": s.dispute_review_interval_days,
        "rule_switches": s.rule_switches,
        "non_reporting_kinds": s.non_reporting_kinds,
        "member_refresh_interval_months": {
            str(m.member_id): m.refresh_interval_months for m in CreditMemberSetting.objects.all()
        },
        "integration_available": False,
    }


def _decimal(value: Any, name: str, low: Decimal, high: Decimal) -> Decimal:
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        raise errors.Invalid(f"{name} must be a number.") from None
    if not (low <= d <= high):
        raise errors.Invalid(f"{name} must be between {low} and {high}.")
    return d


@transaction.atomic
def update(actor: Actor, audit: AuditActor, changes: dict[str, Any]) -> dict[str, Any]:
    access.require_owner(actor)
    row = get()
    before = snapshot()
    if "utilisation_threshold" in changes:
        row.utilisation_threshold = _decimal(
            changes["utilisation_threshold"], "The threshold", Decimal("0.01"), Decimal("1")
        )
    if "balance_difference_tolerance" in changes:
        row.balance_difference_tolerance = _decimal(
            changes["balance_difference_tolerance"],
            "The tolerance",
            Decimal("0"),
            Decimal("1000000"),
        )
    for name in ("closed_open_delay_days", "dispute_review_interval_days"):
        if name in changes:
            setattr(row, name, int(changes[name]))
    if "rule_switches" in changes:
        unknown = set(changes["rule_switches"]) - set(RULES)
        if unknown:
            raise errors.Invalid(f"There is no rule called {sorted(unknown)[0]}.")
        row.rule_switches = {k: bool(v) for k, v in changes["rule_switches"].items()}
    if "non_reporting_kinds" in changes:
        row.non_reporting_kinds = [str(k) for k in changes["non_reporting_kinds"]]
    row.save()
    for member, months in (changes.get("member_refresh_interval_months") or {}).items():
        if not 1 <= int(months) <= 24:
            raise errors.Invalid("A refresh interval is between 1 and 24 months.")
        CreditMemberSetting.objects.update_or_create(
            member_id=uuid.UUID(member), defaults={"refresh_interval_months": int(months)}
        )
    after = snapshot()
    record_audit(
        audit, "credit.settings.changed", "credit_setting", row.id, before=before, after=after
    )
    return after


def household_aliases() -> dict[str, str]:
    return {a.alias_norm: a.institution_code for a in LenderAlias.objects.all()}


def list_aliases() -> list[LenderAlias]:
    return list(LenderAlias.objects.order_by("alias_norm"))


@transaction.atomic
def add_alias(audit: AuditActor, lender_name: str, institution_code: str) -> LenderAlias:
    norm = lenders.normalise(lender_name)
    if not norm:
        raise errors.Invalid("A lender alias needs a name.")
    row: LenderAlias
    row, created = LenderAlias.objects.update_or_create(
        alias_norm=norm, defaults={"institution_code": institution_code}
    )
    record_audit(
        audit,
        "credit.lender_alias.confirmed",
        "credit_lender_alias",
        row.id,
        after={"alias": norm, "institution_code": institution_code, "created": created},
    )
    return cast("LenderAlias", row)


@transaction.atomic
def delete_alias(actor: Actor, audit: AuditActor, alias_id: uuid.UUID) -> None:
    access.require_owner(actor)
    row: LenderAlias | None = LenderAlias.objects.filter(id=alias_id).first()
    if row is None:
        raise errors.NotFound("No such alias.")
    record_audit(
        audit,
        "credit.lender_alias.removed",
        "credit_lender_alias",
        row.id,
        before={"alias": row.alias_norm, "institution_code": row.institution_code},
    )
    row.delete()
