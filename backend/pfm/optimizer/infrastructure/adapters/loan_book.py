"""LoanBook port over F05's public application layer: the loans the actor may see."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, loan_list, read_models, simulator
from pfm.loans.application.errors import InputsUnknown
from pfm.loans.domain.values import ChargeRule
from pfm.loans.infrastructure.models import Loan
from pfm.optimizer.application.ports import LoanBookResult
from pfm.optimizer.domain.model import ZERO, LoanState, Restrictions, SimulationUnavailable
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator

HUNDRED = Decimal(100)
SKIPPED_KINDS = (Loan.Kind.PRIVATE_GIVEN, Loan.Kind.CREDIT_LINE)


def tax_category(loan: Loan) -> str:
    """Only a self-occupied home loan qualifies for the first release (plan R5)."""
    if loan.kind == Loan.Kind.HOME and loan.purpose in (None, "", "self_occupied"):
        return "home_loan_self_occupied"
    return "none"


class LoanBook:
    def loans(self, actor: Actor, as_of: dt.date, legal_view: bool) -> LoanBookResult:
        basis = "legal" if legal_view else "responsibility"
        sim = LoanSimulator()
        out: list[LoanState] = []
        notes: list[str] = []
        for loan, account in loan_list.visible_loans(actor):
            if (
                loan.lifecycle != Loan.Lifecycle.ACTIVE
                or loan.kind in SKIPPED_KINDS
                or loan.repayment_pattern != Loan.Pattern.EMI
            ):
                continue
            label = account.nickname
            figures = read_models.figures(loan, account, as_of)
            if figures.outstanding is None or figures.outstanding <= 0:
                notes.append(f"{label}: the outstanding amount is not recorded, so it is left out.")
                continue
            term = core.term_on(loan, as_of)
            try:
                state = simulator.state_for(loan, account, figures.outstanding, as_of)
                base = sim.simulate(state, [], "tenure")
            except (InputsUnknown, SimulationUnavailable) as exc:
                notes.append(f"{label}: left out ({exc}).")
                continue
            pct, others = loan_list.my_pct(actor, account, as_of, basis)
            rule = ChargeRule.from_json(loan.prepayment_charge_rule)
            out.append(
                LoanState(
                    loan_id=str(loan.id),
                    kind="loan",
                    label=label,
                    outstanding_principal=figures.outstanding,
                    nominal_rate=Decimal(term.effective_rate or 0) / HUNDRED if term else ZERO,
                    emi=base.first_emi,
                    remaining_months=len(base.rows),
                    simulator_state=state,
                    responsibility_share=None if pct is None else pct / HUNDRED,
                    legal_holder_note="Also held by others." if others else None,
                    accrued_interest=figures.accrued_interest,
                    rate_type="fixed" if term and term.rate_kind == "fixed" else "floating",
                    next_due=figures.next_due,
                    charge_rate=None if rule.percent is None else rule.percent / HUNDRED,
                    gst_rate=(rule.tax_percent or ZERO) / HUNDRED,
                    restrictions=Restrictions(),
                    tax_category=tax_category(loan),
                    person_id=str(actor.person_id),
                    data_status="current" if figures.status != "Unknown" else "unknown",
                    last_reconciled_on=read_models.verified_through(loan),
                )
            )
        return LoanBookResult(out, notes)

    def prepayments(
        self, actor: Actor, loan_id: str, since: dt.date
    ) -> list[tuple[dt.date, Decimal]] | None:
        try:
            loan, _ = core.get_loan(actor, uuid.UUID(loan_id))
        except NotVisible:
            return None
        return [
            (r.paid_on, Decimal(r.principal_amount))
            for r in read_models.current_repayments(loan)
            if r.kind == "part_payment" and r.paid_on >= since
        ]


__all__ = ["LoanBook", "tax_category"]
