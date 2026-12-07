"""Adapters from the tax ports to the other modules' public application interfaces.

Real adapters: people (identity), ledger entry lookup, loans (home-loan interest and principal),
investments (gains, income, 80C-type contributions, foreign holdings; household-level facts shown
for the household owner's tax profile) and obligations (instalment reminders).
Not yet available, so empty (documented in docs/pending-work.md): ledger salary/deduction
categorisation to tax kinds, deposit interest and TDS, Form 16 / AIS / 26AS readers, forecast."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.tax.application.ports import (
    LedgerEntryView,
    Ports,
    TaxDeducted,
)
from pfm.tax.domain.documents import AisDocument, Form16
from pfm.tax.domain.foreign import ForeignHolding
from pfm.tax.domain.reconcile import PlatformFact
from pfm.tax.domain.types import (
    DERIVED,
    ZERO,
    DeductionItem,
    GainItem,
    IncomeItem,
    PropertyItem,
    SalaryItem,
    SourceRef,
)

EQUITY_CLASSES = {"equity", "listed_equity", "equity_mutual_fund"}


def fy_label(fy: int) -> str:
    return f"{fy}-{(fy + 1) % 100:02d}"


class PeopleAdapter:
    def exists(self, person_id: uuid.UUID) -> bool:
        from pfm.identity.application import people

        try:
            people.get_person(person_id)
        except Exception:
            return False
        return True

    def is_primary(self, person_id: uuid.UUID) -> bool:
        from pfm.identity.application.membership import owner_actor

        owner = owner_actor()
        return owner is not None and owner.person_id == person_id

    def name(self, person_id: uuid.UUID) -> str:
        from pfm.identity.application.membership import active_person_name

        return active_person_name(person_id) or "Member"


class LedgerAdapter:
    def salary(self, person_id: uuid.UUID, fy: int) -> list[SalaryItem]:
        return []

    def other_income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]:
        return []

    def deduction_payments(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        return []

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        return []

    def entry(self, ref: SourceRef) -> LedgerEntryView | None:
        from pfm.ledger.application import queries
        from pfm.ledger.infrastructure.models import JournalEntry

        if ref.module != "ledger":
            return None
        try:
            entry = JournalEntry.objects.get(id=uuid.UUID(ref.id), state="posted")
        except (JournalEntry.DoesNotExist, ValueError):
            return None
        flow = queries.entry_cash_flow([entry.id]).get(entry.id, ZERO)
        return LedgerEntryView(ref, abs(flow), entry.entry_date, entry.description)


class DepositsAdapter:
    def interest(self, person_id: uuid.UUID, fy: int, basis: str) -> list[IncomeItem]:
        return []

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        return []

    def foreign_accounts(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]:
        return []

    def joint_unknown(self, person_id: uuid.UUID, fy: int) -> list[str]:
        return []


class LoansAdapter:
    def _rows(self, person_id: uuid.UUID, fy: int) -> list[tuple[Any, Decimal, Decimal]]:
        from pfm.accounts.application import loan_port
        from pfm.loans.application import tax as loan_tax
        from pfm.loans.infrastructure.models import Loan

        out = []
        for loan in Loan.objects.filter(kind="home"):
            account = loan_port.system_loan_account(loan.financial_account_id)
            if account is None:
                continue
            summary = loan_tax.summary(loan, account, fy_label(fy))
            share = next((legal for pid, legal, _resp in summary.holders if pid == person_id), None)
            if share is None:
                continue
            out.append((summary, Decimal(share) / 100, loan.id))
        return out

    def properties(self, person_id: uuid.UUID, fy: int) -> list[PropertyItem]:
        return [
            PropertyItem(
                f"Home loan interest ({s.purpose or 'home'})",
                "let_out" if s.purpose == "let_out" else "self_occupied",
                interest_paid=s.interest_paid * share,
                status=DERIVED,
                source_refs=(SourceRef("loans", "loan", str(loan_id), "Home loan"),),
            )
            for s, share, loan_id in self._rows(person_id, fy)
        ]

    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        return [
            DeductionItem(
                "Home loan principal",
                "loan_principal",
                s.principal_repaid * share,
                status=DERIVED,
                source_refs=(SourceRef("loans", "loan", str(loan_id), "Home loan"),),
            )
            for s, share, loan_id in self._rows(person_id, fy)
            if s.principal_repaid
        ]

    def certificate_differences(self, person_id: uuid.UUID, fy: int) -> list[str]:
        return [
            f"Lender certificate interest differs from recorded interest by "
            f"{s.difference_interest}."
            for s, _share, _id in self._rows(person_id, fy)
            if s.flagged and s.difference_interest is not None
        ]


class InvestmentsAdapter:
    """Investments facts are household-wide, so they are shown for the household owner only."""

    def _primary(self, person_id: uuid.UUID) -> bool:
        return PeopleAdapter().is_primary(person_id)

    def gains(self, person_id: uuid.UUID, fy: int) -> list[GainItem]:
        from pfm.investments.application import public

        if not self._primary(person_id):
            return []
        out = []
        for g in public.realised_gains(fy):
            asset = "listed_equity" if g["asset_class"] in EQUITY_CLASSES else "other"
            out.append(
                GainItem(
                    g["holding_name"],
                    asset,
                    g["acquisition_date"],
                    g["sale_date"],
                    Decimal(g["proceeds_inr"] or g["proceeds"]),
                    Decimal(g["cost_inr"] or g["cost"]),
                    DERIVED,
                    (SourceRef("investments", "holding", g["holding_id"], g["holding_name"]),),
                )
            )
        return out

    def income(self, person_id: uuid.UUID, fy: int) -> list[IncomeItem]:
        from pfm.investments.application import public

        if not self._primary(person_id):
            return []
        return [
            IncomeItem(
                f"{r['holding_name']} income",
                "dividend",
                Decimal(r["gross"]),
                DERIVED,
                tds=Decimal(r["tds"]),
                source_refs=(
                    SourceRef("investments", "holding", r["holding_id"], r["holding_name"]),
                ),
            )
            for r in public.income_summary(fy)
            if r["currency"] == "INR"
        ]

    def deductions(self, person_id: uuid.UUID, fy: int) -> list[DeductionItem]:
        from pfm.investments.application import public

        if not self._primary(person_id):
            return []
        return [
            DeductionItem(
                f"{r['scheme'].upper()} contribution",
                r["scheme"],
                Decimal(r["amount"]),
                None,
                DERIVED,
                (SourceRef("investments", "holding", r["holding_id"], r["scheme"]),),
            )
            for r in public.section_80c_contributions(fy)
            if Decimal(r["amount"]) > 0
        ]

    def tax_deducted(self, person_id: uuid.UUID, fy: int) -> list[TaxDeducted]:
        from pfm.investments.application import public

        if not self._primary(person_id):
            return []
        return [
            TaxDeducted(
                "tds_dividend",
                r["holding_name"],
                Decimal(r["tds"]),
                "investments",
                f"inv:{r['holding_id']}",
                (SourceRef("investments", "holding", r["holding_id"], r["holding_name"]),),
            )
            for r in public.income_summary(fy)
            if Decimal(r["tds"]) > 0
        ]

    def foreign_holdings(self, person_id: uuid.UUID, fy: int) -> list[ForeignHolding]:
        from pfm.investments.application import public

        if not self._primary(person_id):
            return []
        return [
            ForeignHolding(
                r["holding_name"], "", Decimal(r["closing_value"] or "0"), r["currency"], {}
            )
            for r in public.foreign_asset_statement(fy)
        ]

    def platform_facts(self, person_id: uuid.UUID, fy: int) -> list[PlatformFact]:
        return [
            PlatformFact(
                "dividend",
                i.label,
                i.amount,
                i.source_refs[0] if i.source_refs else SourceRef("investments", "income", i.label),
                i.label,
            )
            for i in self.income(person_id, fy)
        ]


class DocumentsAdapter:
    """Form 16, AIS and 26AS readers belong to statement ingestion (OQ-1) and are not built yet."""

    def form16s(self, person_id: uuid.UUID, fy: int) -> list[Form16]:
        return []

    def read_ais(self, document_id: uuid.UUID, kind: str, fy: int) -> AisDocument | None:
        return None


class ObligationsAdapter:
    def upsert_expected(
        self, key: str, person_id: uuid.UUID, due_date: dt.date, amount: Decimal, label: str
    ) -> SourceRef:
        from pfm.audit.application.services import SYSTEM
        from pfm.identity.application.membership import owner_actor
        from pfm.obligations.application import obligations as ob
        from pfm.obligations.application.dto import ObligationData, TermsData
        from pfm.obligations.infrastructure.models import Obligation

        marker = uuid.uuid5(uuid.NAMESPACE_URL, key)
        existing = Obligation.objects.filter(owner_module="tax", source_ref=marker).first()
        if existing is not None:
            return SourceRef("obligations", "obligation", str(existing.id), label)
        actor = owner_actor()
        assert actor is not None, "a household always has an owner"
        created = ob.create(
            actor,
            SYSTEM,
            ObligationData(
                kind="tax",
                payee_label=label,
                terms=TermsData(
                    effective_from=due_date,
                    schedule_kind="one_off",
                    anchor_date=due_date,
                    responsible_person_id=person_id,
                    amount=amount,
                    estimate=amount,
                ),
                source="manual",
                source_ref=marker,
                owner_module="tax",
                confirm_duplicate=True,
            ),
        )
        return SourceRef("obligations", "obligation", str(created.id), label)


class ForecastAdapter:
    def projected_other_income(self, person_id: uuid.UUID, fy: int, as_of: dt.date) -> Decimal:
        return ZERO


def build_default_ports() -> Ports:
    return Ports(
        ledger=LedgerAdapter(),
        deposits=DepositsAdapter(),
        loans=LoansAdapter(),
        investments=InvestmentsAdapter(),
        documents=DocumentsAdapter(),
        obligations=ObligationsAdapter(),
        forecast=ForecastAdapter(),
        people=PeopleAdapter(),
    )
