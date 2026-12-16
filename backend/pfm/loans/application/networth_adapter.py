"""Loans as a net-worth contributor (F07 research R2; F05).

A loan taken is what is still owed on its ledger account; a loan given is money owed to the
household. With no opening balance and no disbursal the amount is Unknown, never zero. Interest
accrued but not charged is left out (loan plan Q3: cash basis).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence

from pfm.accounts.application import loan_port
from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import valued_item
from pfm.identity.application.membership import reader_for
from pfm.ledger.application import reporting_port
from pfm.loans.infrastructure.models import Disbursal, Loan

# The balance sheet's list of loan lines is closed (F07 data-model "Kinds"): a loan against
# property sits with home loans and an education loan with personal loans.
KIND_OF_LOAN = {
    Loan.Kind.HOME: Kind.HOME_LOAN,
    Loan.Kind.LAP: Kind.HOME_LOAN,
    Loan.Kind.VEHICLE: Kind.VEHICLE_LOAN,
    Loan.Kind.PERSONAL: Kind.PERSONAL_LOAN,
    Loan.Kind.EDUCATION: Kind.PERSONAL_LOAN,
    Loan.Kind.GOLD: Kind.GOLD_LOAN,
    Loan.Kind.CREDIT_LINE: Kind.CREDIT_LINE,
    Loan.Kind.PRIVATE_TAKEN: Kind.PRIVATE_LOAN_TAKEN,
    Loan.Kind.PRIVATE_GIVEN: Kind.RECEIVABLE_PERSON,
}


class LoansContributor:
    module = "loans"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        accounts = loan_port.every_loan_account()
        if acting_person is not None:
            visible = loan_port.visible_ids(reader_for(acting_person))
            accounts = [a for a in accounts if a.id in visible]
        if not accounts or not as_of_dates:
            return result
        loans = {loan.financial_account_id: loan for loan in Loan.objects.all()}
        disbursed = set(Disbursal.objects.values_list("loan_id", flat=True))
        balances = reporting_port.balances_as_of_many(
            [a.ledger_account_id for a in accounts], list(as_of_dates)
        )
        shares = loan_port.shares_over([a.id for a in accounts], as_of_dates)
        for account in accounts:
            loan = loans.get(account.id)
            given = account.type == loan_port.TYPE_RECEIVABLE
            fallback = Kind.RECEIVABLE_PERSON if given else Kind.OTHER_PAYABLE
            kind = KIND_OF_LOAN[Loan.Kind(loan.kind)] if loan else fallback
            has_basis = account.opening_balance_known or (loan is not None and loan.id in disbursed)
            name = account.nickname
            for day in as_of_dates:
                if account.open_date > day or (account.close_date and account.close_date < day):
                    continue
                value, reason, item_kind = None, None, kind
                if not has_basis:
                    if loan is not None and loan.lifecycle != Loan.Lifecycle.ACTIVE:
                        continue
                    reason = UnknownReason.UNKNOWN_OUTSTANDING
                else:
                    value = balances[(account.ledger_account_id, day)]
                    if value == 0:
                        continue
                    if value < 0:  # paid past zero: the other side now owes the difference
                        value = -value
                        item_kind = Kind.OTHER_PAYABLE if given else Kind.OTHER_ASSET
                    if account.currency != "INR":
                        value, reason = None, UnknownReason.NO_EXCHANGE_RATE
                result[day].append(
                    valued_item(
                        module=self.module,
                        record_kind="loan" if loan else "financial_account",
                        record_id=loan.id if loan else account.id,
                        kind=item_kind,
                        label=f"{name} ····{account.last4}" if account.last4 else name,
                        day=day,
                        value=value,
                        unknown_reason=reason,
                        shares=shares.get((account.id, day), ()),
                        viewer=acting_person,
                        valuation_source="loan ledger balance",
                        fix_link=f"/loans/{loan.id}" if loan else f"/accounts/{account.id}",
                    )
                )
        return result

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        return []  # outstanding moves only with ledger entries, which the dashboard already watches

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, frozenset(KIND_OF_LOAN.values()))
