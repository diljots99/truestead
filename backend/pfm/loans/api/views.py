"""Loans API. Every view is thin: parse, call the application, return."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.accounts.application import loan_port
from pfm.common.api.household import audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible
from pfm.loans.api.common import LoanView, body, day, dec, money_out, uid
from pfm.loans.application import (
    calculators,
    charges,
    core,
    disbursals,
    expected_emis,
    lifecycle,
    loan_list,
    ltv,
    pledges,
    private_loans,
    read_models,
    refinance,
    register,
    repayments,
    schedule,
    soa,
    tax,
    terms,
)
from pfm.loans.application import settings as loan_settings
from pfm.loans.domain.soa import SoaRowFact
from pfm.loans.infrastructure.models import (
    Loan,
    LoanSoa,
    LoanSoaRow,
    Pledge,
    PrivateLoanTerms,
    Repayment,
    SoaMatch,
)

CREATED = status.HTTP_201_CREATED
ZERO = Decimal(0)


def loan_json(
    loan: Loan, account: loan_port.LoanAccount, actor: Any, as_of: Any = None
) -> dict[str, Any]:
    f = read_models.figures(loan, account, as_of)
    pct, others = loan_list.my_pct(actor, account, f.as_of, "responsibility")
    c = account.currency
    return {
        "id": str(loan.id),
        "financial_account_id": str(account.id),
        "kind": loan.kind,
        "nickname": account.nickname,
        "last4": account.last4,
        "purpose": loan.purpose,
        "lender_institution_code": loan.lender_institution_code,
        "lender_person_id": str(loan.lender_person_id) if loan.lender_person_id else None,
        "lifecycle": loan.lifecycle,
        "repayment_pattern": loan.repayment_pattern,
        "emi_day": loan.emi_day,
        "interest_method": loan.interest_method,
        "sanctioned_amount": money_out(loan.sanctioned_amount, c),
        "credit_limit": money_out(loan.credit_limit, c),
        "outstanding": money_out(f.outstanding, c),
        "outstanding_status": f.status,
        "as_of": f.as_of.isoformat(),
        "accrued_interest": money_out(f.accrued_interest, c),
        "sanctioned_undisbursed": money_out(f.sanctioned_undisbursed, c),
        "available_limit": money_out(f.available_limit, c),
        "next_due": f.next_due.isoformat() if f.next_due else None,
        "my_responsibility_pct": str(pct) if pct is not None else None,
        "held_in_someone_elses_name": others,
        "prepayment_charge_rule": loan.prepayment_charge_rule,
        "foreclosure_charge_rule": loan.foreclosure_charge_rule,
        "has_full_number": account.has_full_number,
    }


def term_input(body: dict[str, Any]) -> register.TermInput:
    return register.TermInput(
        effective_from=day(body.get("effective_from"), "effective date", True),  # type: ignore[arg-type]
        rate_kind=body.get("rate_kind", "fixed"),
        fixed_rate=dec(body.get("fixed_rate")),
        benchmark_name=body.get("benchmark_name"),
        benchmark_value=dec(body.get("benchmark_value")),
        spread=dec(body.get("spread")),
        emi_amount=dec(body.get("emi_amount")),
        tenure_months=body.get("tenure_months"),
        change_kind=body.get("change_kind", "other"),
        moratorium_until=day(body.get("moratorium_until")),
        note=body.get("note"),
    )


class LoansView(LoanView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        basis = request.query_params.get("basis", "responsibility")
        rows = loan_list.rows(actor, basis)
        return Response({"results": [loan_json(r.loan, r.account, actor) for r in rows]})

    @idempotent
    def post(self, request: Request) -> Response:
        b = body(request)
        shares = [
            (
                uuid.UUID(h["person_id"]),
                Decimal(str(h["legal_pct"])),
                dec(h.get("responsibility_pct")),
            )
            for h in b.get("holders", [])
        ]
        start = b.get("start_date") or b.get("open_date")
        data = register.NewLoan(
            kind=b.get("kind", ""),
            nickname=b.get("nickname", ""),
            currency=b.get("currency", "INR"),
            open_date=day(b.get("open_date"), "open date", True),  # type: ignore[arg-type]
            holders=shares,
            lender_institution_code=b.get("lender_institution_code"),
            lender_name=b.get("lender_name"),
            lender_person_id=uid(b.get("lender_person_id")),
            account_number=b.get("account_number"),
            last4=b.get("last4"),
            purpose=b.get("purpose"),
            sanctioned_amount=dec(b.get("sanctioned_amount")),
            start_date=day(b.get("start_date")),
            repayment_pattern=b.get("repayment_pattern", "emi"),
            emi_day=b.get("emi_day"),
            repaying_financial_account_id=uid(b.get("repaying_financial_account_id")),
            interest_method=b.get("interest_method"),
            emi_rounding=b.get("emi_rounding"),
            maturity_date=day(b.get("maturity_date")),
            bullet_amount=dec(b.get("bullet_amount")),
            credit_limit=dec(b.get("credit_limit")),
            limit_valid_to=day(b.get("limit_valid_to")),
            prepayment_charge_rule=b.get("prepayment_charge_rule") or {},
            foreclosure_charge_rule=b.get("foreclosure_charge_rule") or {},
            ltv_max_percent=dec(b.get("ltv_max_percent")),
            ltv_warning_percent=dec(b.get("ltv_warning_percent")),
            terms=term_input({"effective_from": start, **b["terms"]}) if b.get("terms") else None,
            opening_outstanding=dec(b.get("opening_outstanding")),
            opening_date=day(b.get("opening_date")),
        )
        actor = request_actor(request)
        loan, account = register.register_loan(actor, audit_actor(request), data)
        return Response(loan_json(loan, account, actor), status=CREATED)


class TotalsView(LoanView):
    def get(self, request: Request) -> Response:
        t = loan_list.totals(
            request_actor(request),
            day(request.query_params.get("as_of")),
            request.query_params.get("basis", "responsibility"),
        )
        return Response(
            {
                "as_of": t.as_of.isoformat(),
                "label": "Projection" if t.projection else "Recorded",
                "basis": t.basis,
                "total_outstanding": money_out(t.total_outstanding),
                "my_share": money_out(t.my_share),
                "unknown_count": t.unknown_count,
                "card_emi_remaining": money_out(t.card_emi_remaining),
                "card_emi_count": t.card_emi_count,
                "lent_out": money_out(t.lent_out),
            }
        )


class LoanDetailView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        as_of = day(request.query_params.get("as_of"))
        return Response(loan_json(loan, account, request_actor(request), as_of))

    @idempotent
    def patch(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        changes: dict[str, Any] = {}
        money_keys = ("sanctioned_amount", "bullet_amount", "credit_limit")
        for key, value in body(request).items():
            if key.endswith("_date") or key == "limit_valid_to":
                value = day(value)
            elif key in (*money_keys, "ltv_max_percent", "ltv_warning_percent"):
                value = dec(value)
            elif key == "repaying_financial_account_id":
                value = uid(value)
            changes[key] = value
        register.update_loan(request_actor(request), audit_actor(request), loan, changes)
        return Response(loan_json(loan, account, request_actor(request)))


class RevealView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        _, account = self.loan(request, loan_id)
        number, at = loan_port.reveal_number(
            request_actor(request), audit_actor(request), account.id
        )
        return Response({"loan_number": number, "revealed_at": at.isoformat()})


class CloseView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        on = day(body(request).get("closed_on"))
        lifecycle.close(request_actor(request), audit_actor(request), loan, on)
        return Response(loan_json(loan, account, request_actor(request)))


class ReopenView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        reason = body(request).get("reason", "")
        lifecycle.reopen(request_actor(request), audit_actor(request), loan, reason)
        return Response(loan_json(loan, account, request_actor(request)))


class DisbursalsView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        row = disbursals.record_disbursal(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            on=day(b.get("disbursal_date"), "disbursal date", True),  # type: ignore[arg-type]
            amount=dec(b.get("amount"), "amount", True),  # type: ignore[arg-type]
            recipient_kind=b.get("recipient_kind", "own_account"),
            recipient_financial_account_id=uid(b.get("recipient_financial_account_id")),
            recipient_person_id=uid(b.get("recipient_person_id")),
        )
        return Response({"id": str(row.id), "entry_id": str(row.entry_id)}, status=CREATED)


def repayment_json(r: Repayment, currency: str) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "paid_on": r.paid_on.isoformat(),
        "kind": r.kind,
        "principal": money_out(r.principal_amount, currency),
        "interest": money_out(r.interest_amount, currency),
        "charges": money_out(r.charges_amount, currency),
        "split_status": r.split_status.capitalize(),
        "entry_id": str(r.entry_id),
        "payer_untracked": r.payer_untracked,
    }


class RepaymentsView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        rows = repayments.list_repayments(loan)
        return Response({"results": [repayment_json(r, account.currency) for r in rows]})

    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        data = repayments.PaymentInput(
            paid_on=day(b.get("paid_on"), "payment date", True),  # type: ignore[arg-type]
            amount=dec(b.get("amount"), "amount", True),  # type: ignore[arg-type]
            kind=b.get("kind", "emi"),
            principal=dec(b.get("principal")),
            interest=dec(b.get("interest")),
            charges=[
                repayments.ChargeInput(
                    c["kind"], dec(c.get("amount")) or ZERO, dec(c.get("tax")) or ZERO
                )
                for c in b.get("charges", [])
            ],
            from_financial_account_id=uid(b.get("from_financial_account_id")),
            existing_entry_id=uid(b.get("existing_entry_id")),
            payer_person_id=uid(b.get("payer_person_id")),
            payer_untracked=bool(b.get("payer_untracked")),
            occurrence_date=day(b.get("occurrence_date")),
        )
        row = repayments.record_repayment(
            request_actor(request), audit_actor(request), loan, account, data
        )
        return Response(repayment_json(row, account.currency), status=CREATED)


class CorrectSplitView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID, repayment_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        old = Repayment.objects.filter(id=repayment_id, loan=loan).first()
        if old is None:
            raise NotVisible("No such payment.")
        b = body(request)
        row = repayments.correct_split(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            old,
            principal=dec(b.get("principal"), "principal", True),  # type: ignore[arg-type]
            interest=dec(b.get("interest"), "interest", True),  # type: ignore[arg-type]
        )
        return Response(repayment_json(row, account.currency), status=CREATED)


class ExpectedView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        return Response(
            {
                "results": [
                    {
                        "expected_id": str(e.expected_id),
                        "occurrence_date": e.occurrence_date.isoformat(),
                        "expected_amount": money_out(e.expected_amount, account.currency),
                        "status": e.status,
                        "paid_on": e.paid_on.isoformat() if e.paid_on else None,
                    }
                    for e in expected_emis.list_for(loan)
                ]
            }
        )


class ChargesView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        return Response({"cost_summary": charges.cost_summary(loan)})

    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        row = charges.record_charge(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            kind=b.get("kind", ""),
            charged_on=day(b.get("charged_on"), "charge date", True),  # type: ignore[arg-type]
            amount=dec(b.get("amount"), "amount", True),  # type: ignore[arg-type]
            tax_amount=dec(b.get("tax_amount")) or ZERO,
            from_financial_account_id=uid(b.get("from_financial_account_id")),
        )
        return Response({"id": str(row.id), "entry_id": str(row.entry_id)}, status=CREATED)


class TermsView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        return Response(
            {
                "results": [
                    {
                        "id": str(t.id),
                        "effective_from": t.effective_from.isoformat(),
                        "rate_kind": t.rate_kind,
                        "effective_rate": str(t.effective_rate)
                        if t.effective_rate is not None
                        else None,
                        "emi_amount": money_out(t.emi_amount),
                        "tenure_months_remaining": t.tenure_months_remaining,
                        "change_kind": t.change_kind,
                        "superseded": t.superseded_by.exists(),
                    }
                    for t in terms.history(loan)
                ]
            }
        )

    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        row = terms.record_change(
            request_actor(request),
            audit_actor(request),
            loan,
            term_input(body(request)),
            correct=bool(body(request).get("correct")),
        )
        return Response({"id": str(row.id)}, status=CREATED)


class ScheduleView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        v = schedule.view(loan, account)
        return Response(
            {
                "projection_available": v.projection_available,
                "reason": v.reason,
                "assumptions": list(v.assumptions),
                "rows": [
                    {
                        "due_date": r.due_date.isoformat(),
                        "kind": r.kind,
                        "emi": money_out(r.emi),
                        "interest": money_out(r.interest),
                        "principal": money_out(r.principal),
                        "closing": money_out(r.closing),
                    }
                    for r in v.rows
                ],
            }
        )


class CalculatorView(LoanView):
    def post(self, request: Request, which: str) -> Response:
        loan, account = self.loan(request, uid(body(request).get("loan_id")) or uuid.UUID(int=0))
        on = day(body(request).get("on"), "date") or core.today()
        if which == "part-payment":
            amount = dec(body(request).get("amount"), "amount", True)
            r = calculators.part_payment(loan, account, amount, on)  # type: ignore[arg-type]
            return Response(
                {
                    "label": "Projection",
                    "charge": money_out(r.charge),
                    "tax": money_out(r.tax),
                    "charge_known": r.charge_known,
                    "options": [
                        {
                            "kind": o.kind,
                            "new_emi": money_out(o.new_emi),
                            "end_date": o.end_date.isoformat() if o.end_date else None,
                            "months_saved": o.months_saved,
                            "interest_saved": money_out(o.interest_saved),
                        }
                        for o in r.options
                    ],
                    "assumptions": list(r.assumptions),
                }
            )
        f = calculators.foreclosure(loan, account, on)
        return Response(
            {
                "label": "Estimate. Confirm the exact amount with the lender.",
                "principal": money_out(f.principal),
                "accrued_interest": money_out(f.accrued_interest),
                "charge": money_out(f.charge),
                "tax": money_out(f.tax),
                "total": money_out(f.total),
                "assumptions": list(f.assumptions),
            }
        )


class PledgesView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        return Response(
            {
                "results": [
                    {
                        "id": str(p.id),
                        "description": p.description,
                        "weight_grams": str(p.weight_grams),
                        "purity_karat": p.purity_karat,
                        "state": p.state,
                    }
                    for p in Pledge.objects.filter(loan=loan)
                ]
            }
        )

    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        b = body(request)
        p = pledges.add_pledge(
            request_actor(request),
            audit_actor(request),
            loan,
            description=b.get("description", ""),
            weight_grams=dec(b.get("weight_grams"), "weight", True),  # type: ignore[arg-type]
            pledged_on=day(b.get("pledged_on"), "pledge date", True),  # type: ignore[arg-type]
            karat=b.get("karat"),
            fineness=b.get("fineness"),
            pledge_ref=b.get("pledge_ref"),
        )
        return Response({"id": str(p.id)}, status=CREATED)


class PledgeReleaseView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID, pledge_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        pledge = Pledge.objects.filter(id=pledge_id, loan=loan).first()
        if pledge is None:
            raise NotVisible("No such pledge.")
        on = day(body(request).get("released_on"), "release date", True)
        pledges.release(request_actor(request), audit_actor(request), loan, pledge, on)  # type: ignore[arg-type]
        return Response({"id": str(pledge.id), "state": "released"})


class LtvView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        r = ltv.compute(loan, account)
        return Response(
            {
                "ltv_percent": str(r.ltv_percent) if r.ltv_percent is not None else None,
                "status": "Derived" if r.ltv_percent is not None else "Unknown",
                "reason": r.reason,
                "warning_percent": str(r.warning_percent),
                "max_percent": str(r.max_percent) if r.max_percent is not None else None,
                "warning_trigger_rate": money_out(r.warning_trigger_rate),
                "limit_trigger_rate": money_out(r.limit_trigger_rate),
                "rate_date": r.rate_date.isoformat() if r.rate_date else None,
            }
        )


class PrivateTermsView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        t = PrivateLoanTerms.objects.filter(loan=loan).first()
        return Response(
            {
                f: (str(getattr(t, f)) if t is not None and getattr(t, f) is not None else None)
                for f in private_loans.FIELDS
            }
        )

    @idempotent
    def put(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        data = dict(body(request))
        for k in ("interest_rate", "instalment_amount"):
            if k in data:
                data[k] = dec(data[k])
        if "target_date" in data:
            data["target_date"] = day(data["target_date"])
        private_loans.set_terms(request_actor(request), audit_actor(request), loan, data)
        return Response({"ok": True})


class GuidanceView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        g = private_loans.commitment_guidance(loan, account)
        return Response(
            {
                "suggested_instalment": money_out(g.suggested_instalment),
                "label": "Suggestion",
                "progress": g.progress,
            }
        )


class InterestDueView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        v = private_loans.interest_due(loan, account)
        return Response(
            {"interest_due": money_out(v), "status": "Derived" if v is not None else "Unknown"}
        )


class RefinanceView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        n = b["new_loan"]
        on = day(b.get("on"), "date", True)
        new_data = register.NewLoan(
            kind=n["kind"],
            nickname=n["nickname"],
            currency=account.currency,
            open_date=on,  # type: ignore[arg-type]
            holders=[
                (h.person_id, h.legal_pct, h.responsibility_pct)
                for h in loan_port.holders(account.id, core.today())
            ],
            lender_institution_code=n.get("lender_institution_code"),
            lender_name=n.get("lender_name"),
            sanctioned_amount=dec(n.get("sanctioned_amount")),
            start_date=on,
            emi_day=n.get("emi_day"),
            repaying_financial_account_id=uid(n.get("repaying_financial_account_id")),
            terms=term_input({"effective_from": b.get("on"), **n["terms"]})
            if n.get("terms")
            else None,
        )
        new, link = refinance.record_refinance(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            new_data,
            on=on,  # type: ignore[arg-type]
            kind=b.get("link_kind", "refinance"),
            topup_to_financial_account_id=uid(b.get("account_id")),
            topup=dec(b.get("topup")) or ZERO,
            fees=dec(b.get("fees")) or ZERO,
        )
        return Response({"new_loan_id": str(new.id), "link_id": str(link.id)}, status=CREATED)


class HistoryView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        return Response(
            {
                "results": [
                    {
                        "old_loan_id": str(link.old_loan_id),
                        "new_loan_id": str(link.new_loan_id),
                        "kind": link.kind,
                        "linked_on": link.linked_on.isoformat(),
                    }
                    for link in refinance.history(loan)
                ]
            }
        )


class TaxView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        s = tax.summary(loan, account, request.query_params.get("fy", ""))
        return Response(
            {
                "financial_year": s.financial_year,
                "interest_paid": money_out(s.interest_paid),
                "principal_repaid": money_out(s.principal_repaid),
                "purpose": s.purpose,
                "holders": [
                    {"person_id": str(p), "legal_pct": str(lg), "responsibility_pct": str(r)}
                    for p, lg, r in s.holders
                ],
                "certificate_interest": money_out(s.certificate_interest),
                "difference_interest": money_out(s.difference_interest),
                "flagged": s.flagged,
            }
        )


class CertificatesView(LoanView):
    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        c = tax.store_certificate(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            fy=b.get("financial_year", ""),
            interest_amount=dec(b.get("interest_amount"), "interest", True),  # type: ignore[arg-type]
            principal_amount=dec(b.get("principal_amount")),
        )
        return Response({"id": str(c.id), "flagged": c.flagged}, status=CREATED)


def soa_json(s: LoanSoa) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "state": s.state,
        "period_start": s.period_start.isoformat(),
        "period_end": s.period_end.isoformat(),
        "opening_principal": money_out(s.opening_principal),
        "closing_principal": money_out(s.closing_principal),
        "implied_rate": str(s.implied_rate) if s.implied_rate is not None else None,
        "rate_change_flag": s.rate_change_flag,
        "rows": [
            {
                "id": str(r.id),
                "row_no": r.row_no,
                "row_date": r.row_date.isoformat(),
                "kind": r.row_kind,
                "principal": money_out(r.principal),
                "interest": money_out(r.interest),
            }
            for r in s.rows.order_by("row_no")
        ],
    }


class SoasView(LoanView):
    def get(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, _ = self.loan(request, loan_id)
        rows = LoanSoa.objects.filter(loan=loan).order_by("-period_end")
        return Response({"results": [soa_json(s) for s in rows]})

    @idempotent
    def post(self, request: Request, loan_id: uuid.UUID) -> Response:
        loan, account = self.loan(request, loan_id)
        b = body(request)
        rows = [
            SoaRowFact(
                int(r["row_no"]),
                day(r["row_date"], "row date", True),  # type: ignore[arg-type]
                r["kind"],
                dec(r.get("principal")) or ZERO,
                dec(r.get("interest")) or ZERO,
                dec(r.get("charges")) or ZERO,
                dec(r.get("total")) or ZERO,
                r.get("reference"),
            )
            for r in b.get("rows", [])
        ]
        s = soa.import_soa(
            request_actor(request),
            audit_actor(request),
            loan,
            account,
            period_start=day(b.get("period_start"), "period start", True),  # type: ignore[arg-type]
            period_end=day(b.get("period_end"), "period end", True),  # type: ignore[arg-type]
            opening=dec(b.get("opening_principal"), "opening", True),  # type: ignore[arg-type]
            closing=dec(b.get("closing_principal"), "closing", True),  # type: ignore[arg-type]
            rows=rows,
            source=b.get("source", "manual_summary"),
            document_id=uid(b.get("document_id")),
        )
        return Response(soa_json(s), status=CREATED)


def _soa(view: LoanView, request: Request, soa_id: uuid.UUID) -> tuple[Any, LoanSoa]:
    s = LoanSoa.objects.filter(id=soa_id).first()
    if s is None:
        raise NotVisible("No such statement.")
    _, account = view.loan(request, s.loan_id)
    return account, s


class SoaDetailView(LoanView):
    def get(self, request: Request, soa_id: uuid.UUID) -> Response:
        _, s = _soa(self, request, soa_id)
        return Response(soa_json(s))


class ProposeView(LoanView):
    @idempotent
    def post(self, request: Request, soa_id: uuid.UUID) -> Response:
        _, s = _soa(self, request, soa_id)
        ms = soa.propose(request_actor(request), audit_actor(request), s)
        return Response(
            {
                "results": [
                    {
                        "id": str(m.id),
                        "row_id": str(m.soa_row_id),
                        "entry_id": str(m.entry_id) if m.entry_id else None,
                        "reasons": m.reasons,
                        "difference_kind": m.difference_kind,
                    }
                    for m in ms
                ]
            },
            status=CREATED,
        )


class ConfirmView(LoanView):
    @idempotent
    def post(self, request: Request, soa_id: uuid.UUID) -> Response:
        account, s = _soa(self, request, soa_id)
        actor, audit = request_actor(request), audit_actor(request)
        done = []
        for match_id in body(request).get("match_ids", []):
            m = SoaMatch.objects.filter(id=match_id, soa_row__soa=s).first()
            if m is None:
                raise NotVisible("No such match.")
            done.append(str(soa.confirm(actor, audit, account, m).id))
        return Response(
            {"confirmed": done, "reconciled": soa.try_reconcile(actor, audit, account, s)}
        )


class ResolveRowView(LoanView):
    @idempotent
    def post(self, request: Request, soa_id: uuid.UUID, row_id: uuid.UUID) -> Response:
        _, s = _soa(self, request, soa_id)
        row = LoanSoaRow.objects.filter(id=row_id, soa=s).first()
        if row is None:
            raise NotVisible("No such row.")
        m = soa.resolve_missing(
            request_actor(request), audit_actor(request), row, body(request).get("how", "")
        )
        return Response({"id": str(m.id), "state": m.state})


class SettingsView(LoanView):
    def get(self, request: Request) -> Response:
        return Response(loan_settings.settings_json(loan_settings.get()))

    @idempotent
    def put(self, request: Request) -> Response:
        row = loan_settings.update(
            request_actor(request), audit_actor(request), dict(body(request))
        )
        return Response(loan_settings.settings_json(row))
