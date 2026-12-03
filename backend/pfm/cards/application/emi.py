"""EMI plans on a card: create, file instalments, flag differences, pre-close, complete (US3)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application.card_port import CardAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.cards.application import emi_posting, fmt, profiles
from pfm.cards.application.dto import EmiInstalmentLine, PlanTerms
from pfm.cards.domain import emi as rules
from pfm.cards.infrastructure.models import (
    CardProfile,
    CardStatement,
    EmiInstalment,
    EmiPlan,
    EmiPrincipalMismatch,
)
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor

ZERO = Decimal(0)
OPEN_STATES = (EmiPlan.State.ACTIVE, EmiPlan.State.PRE_CLOSED)


def _audit_plan(audit: AuditActor, action: str, plan: EmiPlan, **after: object) -> None:
    record_audit(
        audit, action, "emi_plan", plan.id, after={"principal": str(plan.principal), **after}
    )


def get_plan(plan_id: uuid.UUID, profile: CardProfile) -> EmiPlan:
    plan: EmiPlan | None = EmiPlan.objects.filter(id=plan_id, profile=profile).first()
    if plan is None:
        raise NotVisible("No such EMI plan.")
    return plan


def remaining(plan: EmiPlan) -> tuple[Decimal, str]:
    """Principal not yet billed and how sure we are: the issuer's figure when the latest
    instalment printed one (verified), else computed from the plan (derived)."""
    latest = plan.instalments.order_by("-sequence").first()
    if latest is not None and latest.issuer_remaining_principal is not None:
        return latest.issuer_remaining_principal, "verified"
    return rules.remaining_principal(
        plan.principal, [i.principal_part for i in plan.instalments.all()]
    ), "derived"


def computed_remaining(plan: EmiPlan) -> Decimal:
    return rules.remaining_principal(
        plan.principal, [i.principal_part for i in plan.instalments.all()]
    )


def _find_plan(profile: CardProfile, terms: PlanTerms) -> EmiPlan | None:
    qs = EmiPlan.objects.filter(profile=profile, principal=terms.principal)
    if terms.tenure_months is not None:
        qs = qs.filter(tenure_months=terms.tenure_months)
    return qs.order_by("start_date").first()


def create_plan(
    audit: AuditActor,
    profile: CardProfile,
    terms: PlanTerms,
    *,
    start_date: dt.date,
    origin: str,
    source_entry_id: uuid.UUID | None = None,
    conversion_posted: bool = False,
) -> EmiPlan:
    if terms.principal <= ZERO:
        raise Problem("The EMI principal must be above zero.")
    if terms.tenure_months is not None and terms.tenure_months <= 0:
        raise Problem("The tenure must be at least one month.")
    if terms.annual_rate is not None and terms.annual_rate < ZERO:
        raise Problem("The interest rate can't be negative.")
    amount = terms.instalment_amount
    if amount is None and terms.annual_rate is not None and terms.tenure_months is not None:
        amount = rules.monthly_instalment(terms.principal, terms.annual_rate, terms.tenure_months)
    plan: EmiPlan = EmiPlan.objects.create(
        profile=profile,
        source_entry_id=source_entry_id,
        principal=terms.principal,
        annual_rate=terms.annual_rate,
        tenure_months=terms.tenure_months,
        instalment_amount=amount,
        processing_fee=terms.processing_fee,
        start_date=start_date,
        origin=origin,
        conversion_posted=conversion_posted,
        fact_status=EmiPlan.Fact.VERIFIED
        if origin == EmiPlan.Origin.STATEMENT
        else EmiPlan.Fact.DERIVED,
        created_by=audit.actor_id,
    )
    _audit_plan(audit, "create", plan, origin=origin, conversion_posted=conversion_posted)
    return plan


@transaction.atomic
def create_owner_plan(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    terms: PlanTerms,
    start_date: dt.date,
    source_entry_id: uuid.UUID | None = None,
) -> EmiPlan:
    profiles.require_owner(actor)
    profile, _ = profiles.visible_profile(actor, account_id)
    return create_plan(
        audit,
        profile,
        terms,
        start_date=start_date,
        origin=EmiPlan.Origin.OWNER,
        source_entry_id=source_entry_id,
    )


def _set_state(audit: AuditActor, plan: EmiPlan, new: str, cause: str) -> None:
    allowed: dict[str, tuple[str, ...]] = {
        EmiPlan.State.ACTIVE: (EmiPlan.State.PRE_CLOSED, EmiPlan.State.COMPLETED),
        EmiPlan.State.PRE_CLOSED: (EmiPlan.State.COMPLETED,),
        EmiPlan.State.COMPLETED: (),
    }
    if new not in allowed[plan.state]:
        raise Conflict(f"This plan is {plan.state} and can't become {new}.")
    old, plan.state = plan.state, new
    plan.save(update_fields=["state"])
    record_audit(
        audit,
        "state_change",
        "emi_plan",
        plan.id,
        before={"state": old},
        after={"state": new, "cause": cause},
    )


def add_instalment(
    audit: AuditActor,
    profile: CardProfile,
    card: CardAccount,
    plan: EmiPlan,
    statement: CardStatement,
    line: EmiInstalmentLine,
) -> tuple[EmiInstalment | None, list[str]]:
    """File one billed instalment. Seen before (same plan and sequence) means nothing happens."""
    flags: list[str] = []
    if plan.instalments.filter(sequence=line.sequence).exists():
        return None, flags
    principal_entry_id = None
    left = computed_remaining(plan)
    post = min(line.principal, left)
    if line.principal > left:
        flags.append("emi_principal_exceeds_plan")
    if plan.conversion_posted and post > ZERO:
        principal_entry_id = emi_posting.post_instalment_principal(
            audit, profile, card, post, statement.statement_date, line.sequence
        )
    row: EmiInstalment = EmiInstalment.objects.create(
        plan=plan,
        statement=statement,
        sequence=line.sequence,
        principal_part=line.principal,
        interest_part=line.interest,
        tax_part=line.tax,
        issuer_remaining_principal=line.issuer_remaining_principal,
        principal_entry_id=principal_entry_id,
        interest_entry_id=line.interest_entry_id,
    )
    computed = computed_remaining(plan)
    if line.issuer_remaining_principal is not None and line.issuer_remaining_principal != computed:
        EmiPrincipalMismatch.objects.create(
            plan=plan,
            instalment=row,
            computed_remaining=computed,
            issuer_remaining=line.issuer_remaining_principal,
        )
        record_audit(
            audit,
            "principal_mismatch",
            "emi_plan",
            plan.id,
            after={"computed": str(computed), "issuer": str(line.issuer_remaining_principal)},
        )
        flags.append("principal_mismatch")  # the plan is never adjusted (FR-014)
    shown, _ = remaining(plan)
    if line.pre_closure and plan.state == EmiPlan.State.ACTIVE:
        _set_state(
            audit, plan, EmiPlan.State.PRE_CLOSED, "statement billed the remaining principal"
        )
    if shown <= ZERO and plan.state in OPEN_STATES:
        _set_state(audit, plan, EmiPlan.State.COMPLETED, "remaining principal reached zero")
    return row, flags


def file_statement_emi(
    audit: AuditActor,
    profile: CardProfile,
    card: CardAccount,
    statement: CardStatement,
    summary: object,
) -> list[str]:
    """Conversions, then instalments, from a recorded statement (both presentations, OQ-2)."""
    flags: list[str] = []
    for conversion in getattr(summary, "emi_conversions", ()):
        plan = _find_plan(profile, conversion.terms)
        if plan is None:
            plan = create_plan(
                audit,
                profile,
                conversion.terms,
                start_date=statement.statement_date,
                origin=EmiPlan.Origin.STATEMENT,
                source_entry_id=conversion.source_entry_id,
                conversion_posted=conversion.credit_shown,
            )
            if conversion.credit_shown:
                emi_posting.post_conversion(audit, profile, card, plan, statement.statement_date)
    for line in getattr(summary, "emi_instalments", ()):
        plan = _plan_for_line(audit, profile, statement, line)
        if plan is None:
            flags.append("emi_instalment_without_plan")
            continue
        _, more = add_instalment(audit, profile, card, plan, statement, line)
        flags += more
    return flags


def _plan_for_line(
    audit: AuditActor, profile: CardProfile, statement: CardStatement, line: EmiInstalmentLine
) -> EmiPlan | None:
    if line.plan_id is not None:
        return EmiPlan.objects.filter(id=line.plan_id, profile=profile).first()
    if line.plan_terms is None:
        # no reference printed: it can only be the card's one open plan; several is ambiguous
        open_plans = active_plans(profile)
        return open_plans[0] if len(open_plans) == 1 else None
    found = _find_plan(profile, line.plan_terms)
    if found is not None:
        return found
    return create_plan(
        audit,
        profile,
        line.plan_terms,
        start_date=statement.statement_date,
        origin=EmiPlan.Origin.STATEMENT,
    )


@transaction.atomic
def pre_close(actor: Actor, audit: AuditActor, plan: EmiPlan) -> EmiPlan:
    """The owner records that the plan is being pre-closed; the statement that bills the
    remaining principal completes it."""
    profiles.require_owner(actor)
    if plan.state != EmiPlan.State.ACTIVE:
        raise Conflict("Only an active plan can be pre-closed.")
    _set_state(audit, plan, EmiPlan.State.PRE_CLOSED, "owner action")
    return plan


def active_plans(profile: CardProfile) -> list[EmiPlan]:
    return list(EmiPlan.objects.filter(profile=profile, state__in=OPEN_STATES))


def plan_json(plan: EmiPlan, currency: str = "INR") -> dict[str, object]:
    def money(v: Decimal | None) -> dict[str, str] | None:
        return fmt.money(v, currency)

    left, status = remaining(plan)
    mismatch = plan.mismatches.order_by("-created_at").first()
    billed = plan.instalments.count()
    return {
        "id": str(plan.id),
        "account_id": str(plan.profile.account_id),
        "state": plan.state,
        "origin": plan.origin,
        "source": "card",
        "principal": money(plan.principal),
        "annual_rate": fmt.amount(plan.annual_rate) if plan.annual_rate is not None else None,
        "tenure_months": plan.tenure_months,
        "instalment_amount": money(plan.instalment_amount),
        "processing_fee": money(plan.processing_fee),
        "start_date": plan.start_date.isoformat(),
        "conversion_posted": plan.conversion_posted,
        "fact_status": plan.fact_status,
        "instalments_billed": billed,
        "instalments_remaining": rules.instalments_remaining(plan.tenure_months, billed),
        "remaining_principal": money(left),
        "remaining_principal_status": status,
        "computed_remaining_principal": money(computed_remaining(plan)),
        "principal_mismatch": None
        if mismatch is None
        else {
            "computed": money(mismatch.computed_remaining),
            "issuer": money(mismatch.issuer_remaining),
        },
        "instalments": [
            {
                "sequence": i.sequence,
                "statement_id": str(i.statement_id),
                "principal": money(i.principal_part),
                "interest": money(i.interest_part),
                "tax": money(i.tax_part),
                "issuer_remaining_principal": money(i.issuer_remaining_principal),
            }
            for i in plan.instalments.order_by("sequence")
        ],
    }
