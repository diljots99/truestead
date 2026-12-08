"""Manual and imported transaction recording (FR-002, FR-008).

One service validates, works out the net amount from the charges, posts through the ledger
templates, writes the audit record and stays idempotent on the natural key. Corrections are a
reversing row, never an edit. Replay (`domain.replay`) decides lots and gains; nothing here
re-implements it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.ids import uuid7
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.investments.application.errors import (
    AlreadyReversed,
    InvalidTransaction,
    SaleExceedsHolding,
)
from pfm.investments.domain import dedup
from pfm.investments.domain.lots import Position, money4
from pfm.investments.domain.replay import NegativeUnits, ReplayError, Txn, replay
from pfm.investments.infrastructure.models import (
    Holding,
    InvestmentTransaction,
    LotAllocation,
    TransactionCharge,
)
from pfm.ledger.application import investments_port as ledger

ADD_TYPES = frozenset(
    ["purchase", "sip_instalment", "rights", "contribution_employee", "contribution_employer"]
)
UNIT_ADD = frozenset({"purchase", "sip_instalment", "rights"})
SALE_TYPES = frozenset({"sale", "redemption", "maturity", "call"})
INCOME_TYPES = frozenset(
    [
        "dividend_payout",
        "coupon",
        "distribution_interest",
        "distribution_dividend",
        "interest_credit",
    ]
)
NO_POSTING = frozenset({"bonus", "split", "merger"})
INCOME_REF = {
    "dividend_payout": "inc.investment.dividend",
    "distribution_dividend": "inc.investment.dividend",
    "coupon": "inc.investment.interest",
    "distribution_interest": "inc.investment.interest",
    "interest_credit": "inc.investment.interest",
}
SYS_TRANSIT = "SYS-INVEST-TRANSIT"
SYS_GAIN = "SYS-REALISED-GAIN"
SYS_TDS = "SYS-TDS"
SYS_OPENING = "SYS-OPENING-EQUITY"
SYS_UNTRACKED = "SYS-UNTRACKED-FUNDING"


@dataclass(frozen=True)
class SourceInfo:
    document_id: uuid.UUID | None = None
    page: int | None = None
    row: int | None = None
    reader_id: str | None = None
    reader_version: str | None = None
    import_id: uuid.UUID | None = None


@dataclass(frozen=True)
class ChargeInput:
    kind: str
    amount: Decimal


@dataclass(frozen=True)
class TxnInput:
    type: str
    trade_date: dt.date
    quantity: Decimal | None = None
    price: Decimal | None = None
    gross_amount: Decimal | None = None
    charges: Sequence[ChargeInput] = ()
    ratio_num: int | None = None
    ratio_den: int | None = None
    principal_amount: Decimal | None = None
    interest_amount: Decimal | None = None
    origin_date: dt.date | None = None
    settle_date: dt.date | None = None
    sequence: int = 0
    treatment: str | None = None  # ledger_started | opening_balance (default: the holding's)
    natural_key: str | None = None
    source: SourceInfo = field(default_factory=SourceInfo)
    fact_status: str = "Inferred"
    corporate_action_id: uuid.UUID | None = None
    sip_plan_id: uuid.UUID | None = None
    paid_out: bool = True  # an interest credit that leaves the balance (False: stays inside)
    description: str = ""


def to_txn(row: InvestmentTransaction) -> Txn:
    return Txn(
        id=row.id,
        type=row.type,
        trade_date=row.trade_date,
        sequence=row.sequence,
        quantity=row.quantity,
        net_amount=row.net_amount,
        ratio_num=row.ratio_num,
        ratio_den=row.ratio_den,
        reverses_id=row.reverses_id,
        origin_date=row.origin_date,
    )


def holding_position(holding: Holding, extra: Sequence[Txn] = ()) -> Position:
    rows = InvestmentTransaction.objects.filter(holding=holding)
    return replay([*(to_txn(r) for r in rows), *extra])


def treatment_for(type_: str, kind: str) -> str:
    """How a charge of `kind` is treated on a transaction of `type_` (data-model.md)."""
    if kind == "tds":
        return "tax_paid_in_advance"
    if type_ in ADD_TYPES or type_ in {"switch_in", "dividend_reinvest", "bonus"}:
        return "capitalised"
    return "reduces_proceeds"


def net_amount(inp: TxnInput, gross: Decimal | None) -> Decimal | None:
    if gross is None:
        return None
    total = Decimal(0)
    for charge in inp.charges:
        treatment = treatment_for(inp.type, charge.kind)
        if treatment == "capitalised":
            total += charge.amount
        elif treatment == "reduces_proceeds":
            total -= charge.amount
        else:
            total -= charge.amount  # TDS: cash received is gross less tax deducted
    return gross + total


def _validate(inp: TxnInput) -> None:
    if inp.type in INCOME_TYPES and inp.quantity is not None:
        raise InvalidTransaction("An income event has no quantity.")
    if inp.type in UNIT_ADD | SALE_TYPES and (inp.quantity is None or inp.quantity <= 0):
        raise InvalidTransaction("Give the number of units above zero.")
    if inp.type in NO_POSTING and inp.type == "split" and not (inp.ratio_num and inp.ratio_den):
        raise InvalidTransaction("A split needs both parts of its ratio.")
    if any(c.amount < 0 for c in inp.charges):
        raise InvalidTransaction("A charge cannot be negative.")
    if inp.gross_amount is not None and inp.gross_amount < 0:
        raise InvalidTransaction("Amounts are positive; the type says which way the money goes.")
    for charge in inp.charges:
        if charge.kind == "tds" and inp.type not in INCOME_TYPES:
            raise InvalidTransaction("Tax deducted at source applies to income events.")
        if inp.type in INCOME_TYPES and charge.kind != "tds":
            raise InvalidTransaction("Record other charges on income as a separate expense.")


def _persist(
    holding: Holding, audit: AuditActor, inp: TxnInput, gross: Decimal | None, net: Decimal | None
) -> InvestmentTransaction:
    key = inp.natural_key or f"manual:{uuid7()}"
    row = InvestmentTransaction(
        holding=holding,
        type=inp.type,
        trade_date=inp.trade_date,
        settle_date=inp.settle_date,
        sequence=inp.sequence,
        quantity=inp.quantity,
        price=inp.price,
        gross_amount=gross,
        net_amount=net,
        ratio_num=inp.ratio_num,
        ratio_den=inp.ratio_den,
        principal_amount=inp.principal_amount,
        interest_amount=inp.interest_amount,
        origin_date=inp.origin_date,
        ledger_treatment=inp.treatment or holding.ledger_treatment,
        source_document_id=inp.source.document_id,
        source_page=inp.source.page,
        source_row=inp.source.row,
        reader_id=inp.source.reader_id,
        reader_version=inp.source.reader_version,
        import_id=inp.source.import_id,
        natural_key=key[:80] if len(key) > 80 else key,
        sip_plan_id=inp.sip_plan_id,
        corporate_action_id=inp.corporate_action_id,
        fact_status=inp.fact_status,
        created_by=audit.actor_id,
    )
    try:
        with transaction.atomic():
            row.save(force_insert=True)
    except IntegrityError as exc:  # pragma: no cover - a race on the unique natural key
        raise InvalidTransaction("This transaction is already recorded.") from exc
    for charge in inp.charges:
        TransactionCharge.objects.create(
            transaction=row,
            kind=charge.kind,
            amount=charge.amount,
            treatment=treatment_for(inp.type, charge.kind),
        )
    return row


def existing(holding: Holding, natural_key: str) -> InvestmentTransaction | None:
    found: InvestmentTransaction | None = InvestmentTransaction.objects.filter(
        holding=holding, natural_key=natural_key
    ).first()
    return found


def _money(amount: Decimal, currency: str) -> Money:
    return Money(money4(amount), currency).rounded()  # the ledger holds the currency's decimals


def _set_posting(
    row: InvestmentTransaction, entry_id: uuid.UUID | None, cash_leg: str
) -> InvestmentTransaction:
    row.journal_entry_id = entry_id
    row.cash_leg_status = cash_leg
    row.save(update_fields=["journal_entry_id", "cash_leg_status"])
    return row


def _persist_allocations(row: InvestmentTransaction, position: Position, cost: Decimal) -> None:
    for part in (a for a in position.allocations if a.sale_id == row.id):
        origin = InvestmentTransaction.objects.get(id=part.origin_id)
        LotAllocation.objects.create(
            sale_transaction=row,
            acquisition_transaction=origin,
            acquisition_date=part.acquired_on,
            units=part.units,
            cost=part.cost,
            proceeds=part.proceeds,
            realised_gain=part.proceeds - part.cost,
            holding_period_days=part.holding_period_days,
        )


def _post(
    holding: Holding,
    row: InvestmentTransaction,
    inp: TxnInput,
    audit: AuditActor,
    position: Position,
) -> None:
    ccy = holding.currency
    net = row.net_amount or Decimal(0)
    from_doc = inp.source.document_id is not None
    status = "Verified" if inp.fact_status == "Verified" else "Inferred"
    ctx = ledger.context(audit, f"investment {inp.type}", status=status, from_document=from_doc)
    desc = inp.description or f"{holding.display_name}: {inp.type.replace('_', ' ')}"
    on = inp.trade_date
    opening = row.ledger_treatment == "opening_balance"
    if inp.type in NO_POSTING:
        _set_posting(row, None, "not_applicable")
    elif inp.type in ADD_TYPES and opening:
        entry = ledger.post_event(
            "investment_opening",
            on=on,
            description=desc,
            ctx=ctx,
            amount=_money(net, ccy),
            holding=holding.ledger_account_id,
            equity=SYS_OPENING,
        )
        _set_posting(row, entry, "not_applicable")
    elif inp.type in ADD_TYPES:
        entry = ledger.post_event(
            "investment_purchase",
            on=on,
            description=desc,
            ctx=ctx,
            cost=_money(net, ccy),
            holding=holding.ledger_account_id,
            transit=SYS_TRANSIT,
        )
        _set_posting(row, entry, "pending_match")
    elif inp.type in SALE_TYPES:
        cost = sum((a.cost for a in position.allocations if a.sale_id == row.id), Decimal(0))
        entry = ledger.post_event(
            "investment_sale",
            on=on,
            description=desc,
            ctx=ctx,
            proceeds=_money(net, ccy),
            cost=_money(cost, ccy),
            holding=holding.ledger_account_id,
            transit=SYS_TRANSIT,
            gain_account=SYS_GAIN,
        )
        _persist_allocations(row, position, cost)
        _set_posting(row, entry, "pending_match")
    elif inp.type in INCOME_TYPES:
        tds = sum((c.amount for c in inp.charges if c.kind == "tds"), Decimal(0))
        inside = inp.type == "interest_credit" and not inp.paid_out
        entry = ledger.post_event(
            "investment_income",
            on=on,
            description=desc,
            ctx=ctx,
            net=_money(net, ccy),
            tds=_money(tds, ccy) if tds else None,
            transit=holding.ledger_account_id if inside else SYS_TRANSIT,
            tds_account=SYS_TDS,
            income_account="SYS-HOUSEHOLD-INCOME",
            category_id=ledger.category_id(INCOME_REF[inp.type]),
        )
        _set_posting(row, entry, "not_applicable" if inside else "pending_match")
    elif inp.type == "dividend_reinvest":
        income = ledger.post_event(
            "investment_income",
            on=on,
            description=desc,
            ctx=ctx,
            net=_money(net, ccy),
            tds=None,
            transit=SYS_TRANSIT,
            tds_account=SYS_TDS,
            income_account="SYS-HOUSEHOLD-INCOME",
            category_id=ledger.category_id(INCOME_REF["dividend_payout"]),
        )
        ledger.post_event(
            "investment_purchase",
            on=on,
            description=desc,
            ctx=ctx,
            cost=_money(net, ccy),
            holding=holding.ledger_account_id,
            transit=SYS_TRANSIT,
        )
        _set_posting(row, income, "not_applicable")
    elif inp.type in {"distribution_capital_repayment", "withdrawal"}:
        entry = ledger.post_event(
            "investment_capital_repayment",
            on=on,
            description=desc,
            ctx=ctx,
            amount=_money(net, ccy),
            holding=holding.ledger_account_id,
            transit=SYS_TRANSIT,
        )
        _set_posting(row, entry, "pending_match")
    elif inp.type in {"p2p_default", "p2p_write_off"}:
        entry = ledger.post_event(
            "investment_write_off",
            on=on,
            description=desc,
            ctx=ctx,
            amount=_money(inp.principal_amount or net, ccy),
            holding=holding.ledger_account_id,
            gain_account=SYS_GAIN,
        )
        _set_posting(row, entry, "not_applicable")
    elif inp.type == "p2p_repayment":
        principal = inp.principal_amount or Decimal(0)
        interest = inp.interest_amount or Decimal(0)
        entry = None
        if principal > 0:
            entry = ledger.post_event(
                "investment_capital_repayment",
                on=on,
                description=desc,
                ctx=ctx,
                amount=_money(principal, ccy),
                holding=holding.ledger_account_id,
                transit=SYS_TRANSIT,
            )
        if interest > 0:
            income = ledger.post_event(
                "investment_income",
                on=on,
                description=desc,
                ctx=ctx,
                net=_money(interest, ccy),
                tds=None,
                transit=SYS_TRANSIT,
                tds_account=SYS_TDS,
                income_account="SYS-HOUSEHOLD-INCOME",
                category_id=ledger.category_id(INCOME_REF["coupon"]),
            )
            entry = entry or income
        _set_posting(row, entry, "pending_match")
    else:  # switch and transfer legs are posted by their own functions
        _set_posting(row, None, "not_applicable")


def _gross(inp: TxnInput) -> Decimal | None:
    if inp.gross_amount is not None:
        return inp.gross_amount
    if inp.quantity is not None and inp.price is not None:
        return money4(inp.quantity * inp.price)
    if inp.type in {"p2p_repayment"}:
        return (inp.principal_amount or Decimal(0)) + (inp.interest_amount or Decimal(0))
    return None


@transaction.atomic
def record(
    actor: Actor, audit: AuditActor, holding: Holding, inp: TxnInput
) -> InvestmentTransaction:
    """Record one transaction and post it. Returns the existing row for a repeated natural key."""
    _validate(inp)
    if inp.natural_key and (found := existing(holding, inp.natural_key)) is not None:
        return found
    gross = _gross(inp)
    needs_amount = inp.type not in NO_POSTING and inp.type not in {"p2p_default", "p2p_write_off"}
    if needs_amount and gross is None:
        raise InvalidTransaction("Give the amount, or the units and the price.")
    net = net_amount(inp, gross)
    row = _persist(holding, audit, inp, gross, net)
    try:
        position = holding_position(holding)
    except NegativeUnits as exc:
        raise SaleExceedsHolding(str(exc)) from exc
    except ReplayError as exc:  # pragma: no cover - _validate refuses what replay would
        raise InvalidTransaction(str(exc)) from exc
    _post(holding, row, inp, audit, position)
    record_audit(
        audit,
        "create",
        "investment_transaction",
        row.id,
        after={
            "holding": str(holding.id),
            "type": inp.type,
            "date": inp.trade_date.isoformat(),
            "net": f"{net:f}" if net is not None else None,
        },
    )
    return row


@transaction.atomic
def reverse(
    actor: Actor, audit: AuditActor, holding: Holding, txn: InvestmentTransaction, reason: str
) -> InvestmentTransaction:
    """Correct by a reversing row: the ledger entry is reversed and any lot allocations stand
    superseded. Refused when later transactions depend on it."""
    if not reason.strip():
        raise InvalidTransaction("Say why you are reversing this transaction.")
    if txn.type == "reversal" or InvestmentTransaction.objects.filter(reverses=txn).exists():
        raise AlreadyReversed("This transaction was already reversed.")
    new = InvestmentTransaction(
        holding=holding,
        type="reversal",
        trade_date=txn.trade_date,
        sequence=txn.sequence,
        natural_key=f"reversal:{txn.id}",
        reverses=txn,
        ledger_treatment=txn.ledger_treatment,
        fact_status="Derived",
        created_by=audit.actor_id,
        cash_leg_status="not_applicable",
    )
    new.save(force_insert=True)
    try:
        holding_position(holding)
    except ReplayError as exc:
        raise InvalidTransaction(
            "Later transactions depend on this one. Reverse those first. " + str(exc)
        ) from exc
    if txn.journal_entry_id is not None:
        reversal_entry = ledger.reverse_entry(
            actor, txn.journal_entry_id, reason, ledger.context(audit, "reversal", status="Derived")
        )
        InvestmentTransaction.objects.filter(id=new.id).update(journal_entry_id=reversal_entry)
        new.refresh_from_db()
    batch = uuid7()
    LotAllocation.objects.filter(sale_transaction=txn, superseded_by_batch__isnull=True).update(
        superseded_by_batch=batch
    )
    record_audit(
        audit,
        "reverse",
        "investment_transaction",
        txn.id,
        after={"reason": reason, "reversal_id": str(new.id)},
    )
    return new


def natural_key_for(
    holding: Holding,
    inp: TxnInput,
    reference: str = "",
) -> str:
    return dedup.natural_key(
        str(holding.id), inp.trade_date, inp.type, inp.quantity, inp.gross_amount, reference
    )


@transaction.atomic
def record_switch(
    actor: Actor,
    audit: AuditActor,
    source: Holding,
    target: Holding,
    on: dt.date,
    units_out: Decimal,
    amount: Decimal,
    units_in: Decimal,
    charges: Sequence[ChargeInput] = (),
) -> tuple[InvestmentTransaction, InvestmentTransaction]:
    """A switch is a redemption and a purchase of equal amounts with no cash (one ledger entry)."""
    if source.currency != target.currency:
        raise InvalidTransaction("A switch is between holdings in one currency.")
    out_inp = TxnInput("switch_out", on, quantity=units_out, gross_amount=amount, charges=charges)
    in_inp = TxnInput("switch_in", on, quantity=units_in, gross_amount=amount)
    net = net_amount(out_inp, amount) or amount
    out_row = _persist(source, audit, out_inp, amount, net)
    in_row = _persist(target, audit, in_inp, amount, amount)
    try:
        position = holding_position(source)
        holding_position(target)
    except NegativeUnits as exc:
        raise SaleExceedsHolding(str(exc)) from exc
    cost = sum((a.cost for a in position.allocations if a.sale_id == out_row.id), Decimal(0))
    entry = ledger.post_event(
        "investment_switch",
        on=on,
        description=f"Switch {source.display_name} to {target.display_name}",
        ctx=ledger.context(audit, "investment switch"),
        redeemed=_money(net, source.currency),
        cost=_money(cost, source.currency),
        old_holding=source.ledger_account_id,
        new_holding=target.ledger_account_id,
        gain_account=SYS_GAIN,
    )
    _persist_allocations(out_row, position, cost)
    for row in (out_row, in_row):
        _set_posting(row, entry, "not_applicable")
    record_audit(
        audit,
        "create",
        "investment_transaction",
        out_row.id,
        after={"switch_to": str(target.id), "amount": f"{net:f}"},
    )
    return out_row, in_row


@transaction.atomic
def record_transfer(
    actor: Actor,
    audit: AuditActor,
    source: Holding,
    target: Holding,
    on: dt.date,
    quantity: Decimal,
) -> list[InvestmentTransaction]:
    """Move units between own holdings (crypto wallet to exchange): lots keep their dates and cost;
    nothing is sold, so nothing is realised."""
    out_inp = TxnInput("crypto_transfer_out", on, quantity=quantity, gross_amount=Decimal(0))
    probe = _persist(source, audit, out_inp, Decimal(0), Decimal(0))
    try:
        position = holding_position(source)
    except NegativeUnits as exc:
        raise SaleExceedsHolding(str(exc)) from exc
    taken = [a for a in position.allocations if a.sale_id == probe.id]
    moved_cost = sum((a.cost for a in taken), Decimal(0))
    created = [probe]
    for index, part in enumerate(taken):
        in_inp = TxnInput(
            "crypto_transfer_in",
            on,
            quantity=part.units,
            gross_amount=part.cost,
            origin_date=part.acquired_on,
            natural_key=f"transfer-in:{probe.id}:{index}",
        )
        created.append(_persist(target, audit, in_inp, part.cost, part.cost))
    entry = (
        ledger.post_event(
            "investment_transfer_between_holdings",
            on=on,
            description=f"Move {source.display_name} to {target.display_name}",
            ctx=ledger.context(audit, "investment transfer"),
            cost=_money(moved_cost, source.currency),
            source=source.ledger_account_id,
            destination=target.ledger_account_id,
        )
        if moved_cost > 0
        else None
    )
    for row in created:
        _set_posting(row, entry, "not_applicable")
    record_audit(
        audit,
        "create",
        "investment_transaction",
        probe.id,
        after={"transfer_to": str(target.id), "units": f"{quantity:f}"},
    )
    return created


def charges_of(row: InvestmentTransaction) -> list[dict[str, Any]]:
    return [
        {"kind": c.kind, "amount": f"{c.amount:f}", "treatment": c.treatment}
        for c in TransactionCharge.objects.filter(transaction=row).order_by("created_at", "id")
    ]
