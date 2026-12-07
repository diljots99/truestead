"""Posting templates: one per accounting event (data-model.md "Posting templates", Principle VII).

A template turns a plain-language event into balanced journal lines. Templates know account ids
and currencies, never the database.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.common.money import Money
from pfm.ledger.domain.entries import Line, Side, reversal_lines


@dataclass(frozen=True)
class AccountRef:
    id: uuid.UUID
    currency: str
    type: str  # asset | liability | equity | income | expense


TemplateFn = Callable[..., tuple[Line, ...]]
_REGISTRY: dict[str, TemplateFn] = {}


def template(kind: str) -> Callable[[TemplateFn], TemplateFn]:
    def register(fn: TemplateFn) -> TemplateFn:
        if kind in _REGISTRY:
            raise ValueError(f"Template {kind!r} already registered")
        _REGISTRY[kind] = fn
        return fn

    return register


def get_template(kind: str) -> TemplateFn:
    try:
        return _REGISTRY[kind]
    except KeyError as exc:
        raise ValueError(f"No posting template for {kind!r}") from exc


def registered_kinds() -> list[str]:
    return sorted(_REGISTRY)


def _line(account: AccountRef, side: Side, amount: Money, **extra: Any) -> Line:
    return Line(
        account_id=account.id, side=side, amount=amount, account_currency=account.currency, **extra
    )


@template("expense")
def expense(
    *,
    amount: Money,
    expense_account: AccountRef,
    paid_from: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """D expense account (+ category tag) / C the asset or liability account paid from."""
    if expense_account.type != "expense":
        raise ValueError("Expense must post to an expense account")
    if paid_from.type not in ("asset", "liability"):
        raise ValueError("Expenses are paid from an asset or liability account")
    return (
        _line(expense_account, Side.DEBIT, amount, category_id=category_id, memo=memo),
        _line(paid_from, Side.CREDIT, amount),
    )


@template("income")
def income(
    *,
    amount: Money,
    income_account: AccountRef,
    received_into: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """D the asset account received into / C income account (+ category tag)."""
    if income_account.type != "income":
        raise ValueError("Income must post to an income account")
    if received_into.type not in ("asset", "liability"):
        raise ValueError("Income is received into an asset or liability account")
    return (
        _line(received_into, Side.DEBIT, amount),
        _line(income_account, Side.CREDIT, amount, category_id=category_id, memo=memo),
    )


@template("reversal")
def reversal(*, lines: tuple[Line, ...]) -> tuple[Line, ...]:
    """Every original line with its side flipped (FR-007)."""
    return reversal_lines(lines)


@template("reclassification")
def reclassification(
    *,
    line: Line,
    to_account: AccountRef,
    counterparty_person_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """The old account takes the opposite side; the new account takes the original side.

    `counterparty_person_id` names the person when the amount moves to Receivables from, or
    Payables to, persons.
    """
    if to_account.currency != line.account_currency:
        raise ValueError("The new account must use the line's currency")
    flip = Side.CREDIT if line.side is Side.DEBIT else Side.DEBIT
    return (
        _line(AccountRef(line.account_id, line.account_currency, ""), flip, line.amount),
        _line(
            to_account,
            line.side,
            line.amount,
            counterparty_person_id=counterparty_person_id,
        ),
    )


@template("fee")
def fee(
    *,
    amount: Money,
    expense_account: AccountRef,
    charged_to: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """A charge the bank took on top of a transfer: D expense (+ category) / C where it came from.

    `charged_to` is Transfer in transit while linking a transfer, or the deposit account for a
    premature-closure penalty.
    """
    if expense_account.type != "expense":
        raise ValueError("A fee posts to an expense account")
    if charged_to.type not in ("asset", "liability"):
        raise ValueError("A fee is charged to an asset or liability account")
    if amount.is_zero() or not amount.is_positive():
        raise ValueError("A fee is a positive amount")
    return (
        _line(expense_account, Side.DEBIT, amount, category_id=category_id, memo=memo),
        _line(charged_to, Side.CREDIT, amount),
    )


@template("transfer")
def transfer(
    *,
    amount: Money,
    from_account: AccountRef | None,
    to_account: AccountRef | None,
    in_transit: AccountRef,
) -> tuple[Line, ...]:
    """D receiving / C sending. One-sided: the missing side is the Transfer in transit account.

    Money sent and not yet received debits transit; money received from an unknown sender
    credits it, so a recorded pair nets to zero (FR-020).
    """
    if from_account is None and to_account is None:
        raise ValueError("A transfer needs at least one account")
    for account in (from_account, to_account):
        if account is not None and account.type not in ("asset", "liability"):
            raise ValueError("Transfers move money between asset or liability accounts")
    if from_account is not None and to_account is not None and from_account.id == to_account.id:
        raise ValueError("A transfer needs two different accounts")
    sending = from_account if from_account is not None else in_transit
    receiving = to_account if to_account is not None else in_transit
    return (_line(receiving, Side.DEBIT, amount), _line(sending, Side.CREDIT, amount))


@template("card_payment")
def card_payment(*, amount: Money, from_account: AccountRef, card: AccountRef) -> tuple[Line, ...]:
    """D card liability / C the account the bill was paid from."""
    if card.type != "liability":
        raise ValueError("A card bill is paid to a credit-card (liability) account")
    if from_account.type != "asset":
        raise ValueError("A card bill is paid from an asset account")
    return (_line(card, Side.DEBIT, amount), _line(from_account, Side.CREDIT, amount))


@template("emi_conversion")
def emi_conversion(
    *, amount: Money, card: AccountRef, emi_principal: AccountRef
) -> tuple[Line, ...]:
    """The issuer converted a purchase to an EMI: D card liability / C the card's EMI principal
    account. Neither income nor expense: the purchase was counted once when it was made."""
    if card.type != "liability" or emi_principal.type != "liability":
        raise ValueError("An EMI conversion moves a balance between two liability accounts")
    return (_line(card, Side.DEBIT, amount), _line(emi_principal, Side.CREDIT, amount))


@template("emi_instalment")
def emi_instalment(
    *, principal: Money, card: AccountRef, emi_principal: AccountRef
) -> tuple[Line, ...]:
    """A billed instalment's principal part: D the EMI principal account / C card liability.
    Interest, fees and GST on them are ordinary expenses posted from the statement."""
    if card.type != "liability" or emi_principal.type != "liability":
        raise ValueError("An EMI instalment moves a balance between two liability accounts")
    return (_line(emi_principal, Side.DEBIT, principal), _line(card, Side.CREDIT, principal))


@dataclass(frozen=True)
class ChargePart:
    """An extra line of a loan payment: a fee or the tax on it, posted to an expense account."""

    amount: Money
    account: AccountRef
    category_id: uuid.UUID | None = None
    memo: str = ""


@template("loan_payment")
def loan_payment(
    *,
    principal: Money,
    interest: Money | None,
    from_account: AccountRef,
    loan: AccountRef,
    interest_account: AccountRef,
    interest_category_id: uuid.UUID | None = None,
    charges: tuple[ChargePart, ...] = (),
    untracked_payer: AccountRef | None = None,
) -> tuple[Line, ...]:
    """D loan (principal) + D interest expense + D charges and tax / C the paying account (FR-019).

    When the payer's account is not tracked, `untracked_payer` (Payables to persons) takes the
    credit instead of `from_account`, so the loan falls and no owned account moves.
    """
    if loan.type != "liability":
        raise ValueError("A loan payment goes to a loan (liability) account")
    if untracked_payer is not None:
        if untracked_payer.type != "liability":
            raise ValueError("An untracked payer is recorded as a payable to a person")
        payer = untracked_payer
    else:
        if from_account.type != "asset":
            raise ValueError("A loan is paid from an asset account")
        payer = from_account
    lines = []
    total = Money(0, principal.currency)
    if not principal.is_zero():
        lines.append(_line(loan, Side.DEBIT, principal))
        total = principal
    if interest is not None and not interest.is_zero():
        if interest_account.type != "expense":
            raise ValueError("Loan interest posts to an expense account")
        lines.append(
            _line(interest_account, Side.DEBIT, interest, category_id=interest_category_id)
        )
        total = total + interest
    for part in charges:
        if part.account.type != "expense":
            raise ValueError("Loan charges post to an expense account")
        if part.amount.is_zero():
            continue
        lines.append(
            _line(
                part.account, Side.DEBIT, part.amount, category_id=part.category_id, memo=part.memo
            )
        )
        total = total + part.amount
    if not lines:
        raise ValueError("A loan payment needs an amount")
    lines.append(_line(payer, Side.CREDIT, total))
    return tuple(lines)


@template("loan_disbursal_to_account")
def loan_disbursal_to_account(
    *, amount: Money, bank: AccountRef, loan: AccountRef
) -> tuple[Line, ...]:
    """The lender paid the owner's own account: D bank / C loan liability."""
    if loan.type != "liability" or bank.type != "asset":
        raise ValueError("A disbursal moves a loan liability into an asset account")
    return (_line(bank, Side.DEBIT, amount), _line(loan, Side.CREDIT, amount))


@template("loan_disbursal_to_party")
def loan_disbursal_to_party(
    *, amount: Money, pending: AccountRef, loan: AccountRef
) -> tuple[Line, ...]:
    """The lender paid a seller or builder: D loan-funded purchases pending / C loan liability.
    No money reached the owner, so it is not income and not spending."""
    if loan.type != "liability" or pending.type != "asset":
        raise ValueError("A party disbursal moves a loan liability into the pending-asset account")
    return (_line(pending, Side.DEBIT, amount), _line(loan, Side.CREDIT, amount))


@template("loan_disbursal_refinance")
def loan_disbursal_refinance(
    *,
    cleared: Money,
    topup: Money | None,
    fees: Money | None,
    old_loan: AccountRef,
    new_loan: AccountRef,
    bank: AccountRef | None,
    fee_account: AccountRef | None = None,
    fee_category_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """A new loan clears an old one: D old loan (cleared) + D bank (top-up) [+ D fees expense /
    C bank] / C new loan (gross = cleared + top-up). Only the fees are an expense."""
    if old_loan.type != "liability" or new_loan.type != "liability":
        raise ValueError("A refinance moves a balance between two loan (liability) accounts")
    topup = topup or Money(0, cleared.currency)
    fees = fees or Money(0, cleared.currency)
    if (topup.is_positive() or fees.is_positive()) and (bank is None or bank.type != "asset"):
        raise ValueError("A top-up or fee needs the owner's asset account")
    lines = [_line(old_loan, Side.DEBIT, cleared)]
    if topup.is_positive():
        assert bank is not None
        lines.append(_line(bank, Side.DEBIT, topup))
    lines.append(_line(new_loan, Side.CREDIT, cleared + topup))
    if fees.is_positive():
        if fee_account is None or fee_account.type != "expense":
            raise ValueError("Refinance fees post to an expense account")
        assert bank is not None
        lines.append(_line(fee_account, Side.DEBIT, fees, category_id=fee_category_id))
        lines.append(_line(bank, Side.CREDIT, fees))
    return tuple(lines)


@template("loan_receivable_advance")
def loan_receivable_advance(
    *, amount: Money, receivable: AccountRef, bank: AccountRef
) -> tuple[Line, ...]:
    """The owner lent money: D loan receivable asset / C the account paid from."""
    if receivable.type != "asset" or bank.type != "asset":
        raise ValueError("Lending moves money between two asset accounts")
    return (_line(receivable, Side.DEBIT, amount), _line(bank, Side.CREDIT, amount))


@template("loan_receivable_repayment")
def loan_receivable_repayment(
    *,
    principal: Money,
    interest: Money | None,
    bank: AccountRef,
    receivable: AccountRef,
    income_account: AccountRef | None = None,
    income_category_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """A borrower repaid: D bank / C loan receivable (principal) + C interest income."""
    if receivable.type != "asset" or bank.type != "asset":
        raise ValueError("A repayment moves money between two asset accounts")
    lines = []
    total = Money(0, principal.currency)
    if principal.is_positive():
        lines.append(_line(receivable, Side.CREDIT, principal))
        total = principal
    if interest is not None and interest.is_positive():
        if income_account is None or income_account.type != "income":
            raise ValueError("Interest received posts to an income account")
        lines.append(_line(income_account, Side.CREDIT, interest, category_id=income_category_id))
        total = total + interest
    if not lines:
        raise ValueError("A repayment needs an amount")
    lines.append(_line(bank, Side.DEBIT, total))
    return tuple(lines)


@template("loan_capitalised_interest")
def loan_capitalised_interest(
    *,
    amount: Money,
    interest_account: AccountRef,
    loan: AccountRef,
    category_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """Interest the lender added to the loan: D interest expense / C loan liability."""
    if loan.type != "liability" or interest_account.type != "expense":
        raise ValueError("Capitalised interest is an expense added to a loan liability")
    return (
        _line(interest_account, Side.DEBIT, amount, category_id=category_id),
        _line(loan, Side.CREDIT, amount),
    )


@template("interest_credit")
def interest_credit(
    *,
    gross: Money,
    tds: Money,
    receiving: AccountRef,
    tds_account: AccountRef,
    income_account: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """Interest paid on a deposit: D the receiving account (net) + D tax deducted at source /
    C interest income (gross, with its category). The net amount can be zero."""
    if income_account.type != "income":
        raise ValueError("Interest posts to an income account")
    if receiving.type not in ("asset", "liability"):
        raise ValueError("Interest is received into an asset or liability account")
    if tds_account.type != "asset":
        raise ValueError("Tax deducted at source is held in an asset account")
    if not gross.is_positive():
        raise ValueError("Interest is a positive amount")
    if tds.amount < 0 or tds.amount > gross.amount:
        raise ValueError("Tax deducted can't be negative or more than the interest")
    net = gross - tds
    lines: list[Line] = []
    if net.is_positive():
        lines.append(_line(receiving, Side.DEBIT, net))
    if tds.is_positive():
        lines.append(_line(tds_account, Side.DEBIT, tds))
    lines.append(_line(income_account, Side.CREDIT, gross, category_id=category_id, memo=memo))
    return tuple(lines)


@template("opening_balance")
def opening_balance(*, amount: Money, account: AccountRef, equity: AccountRef) -> tuple[Line, ...]:
    """Asset: D account / C opening-balance equity. Liability: D equity / C account (US5)."""
    if account.type == "asset":
        return (_line(account, Side.DEBIT, amount), _line(equity, Side.CREDIT, amount))
    if account.type == "liability":
        return (_line(equity, Side.DEBIT, amount), _line(account, Side.CREDIT, amount))
    raise ValueError("Opening balances are set on asset or liability accounts")


@dataclass(frozen=True)
class SplitPartSpec:
    amount: Money
    category_id: uuid.UUID | None = None
    owed_by_person_id: uuid.UUID | None = None
    memo: str = ""


@template("split")
def split(
    *,
    total: Money,
    money_account: AccountRef,
    parts: tuple[SplitPartSpec, ...],
    category_account: AccountRef,
    receivable_account: AccountRef | None,
    receipt: bool = False,
) -> tuple[Line, ...]:
    """One line for the total on the money account, one line per part (FR-022).

    A payment debits an expense account per part, or a receivable from a person when the part is
    owed back (US4 scenario 3). A receipt credits an income account per part.
    """
    if money_account.type not in ("asset", "liability"):
        raise ValueError("A split is paid from, or received into, an asset or liability account")
    if len(parts) < 2:
        raise ValueError("A split needs at least two parts")
    expected = "income" if receipt else "expense"
    if category_account.type != expected:
        raise ValueError(f"Split parts post to an {expected} account")
    part_side = Side.CREDIT if receipt else Side.DEBIT
    total_side = Side.DEBIT if receipt else Side.CREDIT
    lines: list[Line] = []
    for part in parts:
        if part.owed_by_person_id is not None:
            if receipt or receivable_account is None:
                raise ValueError("Only a payment can be partly owed back by someone")
            lines.append(
                _line(
                    receivable_account,
                    part_side,
                    part.amount,
                    counterparty_person_id=part.owed_by_person_id,
                    memo=part.memo,
                )
            )
        else:
            lines.append(
                _line(
                    category_account,
                    part_side,
                    part.amount,
                    category_id=part.category_id,
                    memo=part.memo,
                )
            )
    lines.append(_line(money_account, total_side, total))
    return tuple(lines)


# ------------------------------------------------------------------ investments (F06)
# H = a holding's asset account (holds cost), T = Investment cash in transit, G = realised gains.


def _need(account: AccountRef, kinds: tuple[str, ...], what: str) -> None:
    if account.type not in kinds:
        raise ValueError(f"{what} must be on a {' or '.join(kinds)} account")


def _gain_lines(
    gain_account: AccountRef,
    gain: Money,
) -> tuple[Line, ...]:
    zero = gain.amount == 0
    if zero:
        return ()
    if gain.amount > 0:
        return (_line(gain_account, Side.CREDIT, gain),)
    loss = Money(-gain.amount, gain.currency)
    return (_line(gain_account, Side.DEBIT, loss),)


@template("investment_purchase")
def investment_purchase(
    *, cost: Money, holding: AccountRef, transit: AccountRef
) -> tuple[Line, ...]:
    """D holding (cost including capitalised charges) / C investment cash in transit."""
    _need(holding, ("asset",), "A holding")
    return (_line(holding, Side.DEBIT, cost), _line(transit, Side.CREDIT, cost))


@template("investment_sale")
def investment_sale(
    *,
    proceeds: Money,
    cost: Money,
    holding: AccountRef,
    transit: AccountRef,
    gain_account: AccountRef,
) -> tuple[Line, ...]:
    """D transit (net proceeds) / C holding (FIFO cost) / C realised gain, or D it for a loss."""
    _need(holding, ("asset",), "A holding")
    gain = Money(proceeds.amount - cost.amount, proceeds.currency)
    return (
        _line(transit, Side.DEBIT, proceeds),
        *_gain_lines(gain_account, gain),
        _line(holding, Side.CREDIT, cost),
    )


@template("investment_income")
def investment_income(
    *,
    net: Money,
    tds: Money | None,
    transit: AccountRef,
    tds_account: AccountRef,
    income_account: AccountRef,
    category_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """D transit (net received) / D tax deducted at source / C income (gross, with its category)."""
    _need(income_account, ("income",), "Investment income")
    gross = Money(net.amount + (tds.amount if tds else 0), net.currency)
    lines = [_line(transit, Side.DEBIT, net)]
    if tds is not None and tds.amount > 0:
        lines.append(_line(tds_account, Side.DEBIT, tds))
    lines.append(_line(income_account, Side.CREDIT, gross, category_id=category_id))
    return tuple(lines)


@template("investment_switch")
def investment_switch(
    *,
    redeemed: Money,
    cost: Money,
    old_holding: AccountRef,
    new_holding: AccountRef,
    gain_account: AccountRef,
) -> tuple[Line, ...]:
    """Redeem one scheme and buy another with no cash: D new / C old (cost) and the gain."""
    _need(old_holding, ("asset",), "A holding")
    _need(new_holding, ("asset",), "A holding")
    gain = Money(redeemed.amount - cost.amount, redeemed.currency)
    return (
        _line(new_holding, Side.DEBIT, redeemed),
        *_gain_lines(gain_account, gain),
        _line(old_holding, Side.CREDIT, cost),
    )


@template("investment_capital_repayment")
def investment_capital_repayment(
    *, amount: Money, holding: AccountRef, transit: AccountRef
) -> tuple[Line, ...]:
    """Cash comes back as capital (REIT/InvIT repayment, part redemption): D transit / C holding."""
    return (_line(transit, Side.DEBIT, amount), _line(holding, Side.CREDIT, amount))


@template("investment_transfer_between_holdings")
def investment_transfer_between_holdings(
    *, cost: Money, source: AccountRef, destination: AccountRef
) -> tuple[Line, ...]:
    """Move lots between own holdings at their cost: D destination / C source. No gain."""
    return (_line(destination, Side.DEBIT, cost), _line(source, Side.CREDIT, cost))


@template("investment_write_off")
def investment_write_off(
    *, amount: Money, holding: AccountRef, gain_account: AccountRef
) -> tuple[Line, ...]:
    """A default or write-off: D realised gain (a loss) / C holding."""
    return (_line(gain_account, Side.DEBIT, amount), _line(holding, Side.CREDIT, amount))


@template("investment_opening")
def investment_opening(
    *, amount: Money, holding: AccountRef, equity: AccountRef
) -> tuple[Line, ...]:
    """A holding that existed before the ledger started: D holding / C opening-balance equity."""
    return (_line(holding, Side.DEBIT, amount), _line(equity, Side.CREDIT, amount))


@template("investment_untracked_funding")
def investment_untracked_funding(
    *, amount: Money, transit: AccountRef, equity: AccountRef, outflow: bool = True
) -> tuple[Line, ...]:
    """The cash leg is outside what the platform tracks. For money that left (a purchase): D transit
    / C equity. For money that came in (a sale or income): D equity / C transit."""
    if outflow:
        return (_line(transit, Side.DEBIT, amount), _line(equity, Side.CREDIT, amount))
    return (_line(equity, Side.DEBIT, amount), _line(transit, Side.CREDIT, amount))


@template("investment_cost_adjustment")
def investment_cost_adjustment(
    *, amount: Money, holding: AccountRef, gain_account: AccountRef, cost_increased: bool
) -> tuple[Line, ...]:
    """A re-allocation changed the cost taken by sales. More cost taken: D realised gain / C holding
    (less gain). Less cost taken: D holding / C realised gain (more gain)."""
    if cost_increased:
        return (_line(gain_account, Side.DEBIT, amount), _line(holding, Side.CREDIT, amount))
    return (_line(holding, Side.DEBIT, amount), _line(gain_account, Side.CREDIT, amount))


@template("claim_receivable")
def claim_receivable(
    *,
    amount: Money,
    receivable: AccountRef,
    expense_account: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """A reimbursement claim was filed (F16): D receivable from insurers / C the expense it covers.

    Spending falls by the claimed amount until the insurer pays or disallows it."""
    if receivable.type != "asset":
        raise ValueError("The receivable from insurers is an asset account")
    if expense_account.type != "expense":
        raise ValueError("A claim is set against an expense account")
    return (
        _line(receivable, Side.DEBIT, amount),
        _line(expense_account, Side.CREDIT, amount, category_id=category_id, memo=memo),
    )


@template("claim_settlement")
def claim_settlement(
    *, amount: Money, credit_account: AccountRef, receivable: AccountRef
) -> tuple[Line, ...]:
    """The insurer paid: the bank credit, which arrived as uncategorised income, clears the
    receivable. D uncategorised income / C receivable from insurers."""
    if credit_account.type != "income":
        raise ValueError("The insurer's payment is moved out of an income account")
    if receivable.type != "asset":
        raise ValueError("The receivable from insurers is an asset account")
    return (_line(credit_account, Side.DEBIT, amount), _line(receivable, Side.CREDIT, amount))


@template("claim_writeback")
def claim_writeback(
    *,
    amount: Money,
    expense_account: AccountRef,
    receivable: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """Claim part disallowed or rejected: spending returns (D expense, C receivable)."""
    if expense_account.type != "expense":
        raise ValueError("A written-back claim returns to an expense account")
    if receivable.type != "asset":
        raise ValueError("The receivable from insurers is an asset account")
    return (
        _line(expense_account, Side.DEBIT, amount, category_id=category_id, memo=memo),
        _line(receivable, Side.CREDIT, amount),
    )


@template("advance_rent_release")
def advance_rent_release(
    *,
    amount: Money,
    advance_account: AccountRef,
    income_account: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """A month that was paid in advance has arrived (F22): D rent received in advance (a
    liability) / C rental income (+ category)."""
    if advance_account.type != "liability":
        raise ValueError("Rent received in advance is a liability account")
    if income_account.type != "income":
        raise ValueError("Released rent goes to an income account")
    return (
        _line(advance_account, Side.DEBIT, amount),
        _line(income_account, Side.CREDIT, amount, category_id=category_id, memo=memo),
    )


@template("deposit_settlement")
def deposit_settlement(
    *,
    held: AccountRef,
    receivable: AccountRef,
    income_account: AccountRef,
    expense_account: AccountRef,
    currency: str,
    cost: Decimal,
    arrears: Decimal,
    recharge: Decimal,
    refund: Decimal,
    shortfall: Decimal,
    refund_from: AccountRef | None = None,
    rent_category_id: uuid.UUID | None = None,
    recovery_category_id: uuid.UUID | None = None,
) -> tuple[Line, ...]:
    """Move-out settlement as one entry (F22 R2).

    Debits: the deposit released against the deductions (and the refund when it is paid now),
    plus what the tenant still owes beyond the deposit. Credits: cost recovered, unpaid rent
    received (applying the deposit is the receipt), the unpaid recharge cleared, the refund paid
    out, and the shortfall's own credit (booked as a recovery). A refund not paid now stays in
    the deposit account until it is paid.
    """
    if held.type != "liability" or receivable.type != "asset":
        raise ValueError("The deposit is a liability and what the tenant owes is an asset")
    if income_account.type != "income" or expense_account.type != "expense":
        raise ValueError("Rent is income and a cost recovery is set against an expense")
    if min(cost, arrears, recharge, refund, shortfall) < 0:
        raise ValueError("Settlement amounts cannot be negative")
    if refund > 0 and refund_from is not None and refund_from.type not in ("asset", "liability"):
        raise ValueError("The refund is paid from a money account")

    def money(value: Decimal) -> Money:
        return Money(value, currency)

    lines: list[Line] = []
    applied = cost + arrears + recharge
    paid_now = refund if refund_from is not None else Decimal(0)
    debit_held = applied + paid_now
    if debit_held > 0:
        lines.append(_line(held, Side.DEBIT, money(debit_held)))
    if shortfall > 0:
        lines.append(_line(receivable, Side.DEBIT, money(shortfall)))
    if cost + shortfall > 0:
        lines.append(
            _line(
                expense_account,
                Side.CREDIT,
                money(cost + shortfall),
                category_id=recovery_category_id,
            )
        )
    if arrears > 0:
        lines.append(
            _line(income_account, Side.CREDIT, money(arrears), category_id=rent_category_id)
        )
    if recharge > 0:
        lines.append(_line(receivable, Side.CREDIT, money(recharge)))
    if paid_now > 0 and refund_from is not None:
        lines.append(_line(refund_from, Side.CREDIT, money(paid_now)))
    if not lines:
        raise ValueError("There is nothing to post")
    return tuple(lines)
