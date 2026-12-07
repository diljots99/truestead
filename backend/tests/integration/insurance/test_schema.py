"""T006 and T040: row-level security, append-only tables and the database rules."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.common import tenancy
from pfm.insurance.infrastructure.models import (
    Claim,
    ClaimEvent,
    Policy,
    PolicyEvent,
    PolicyNominee,
    PolicyValue,
    PremiumDue,
    PremiumPayment,
)
from tests.support.networth import post_entry

D = dt.date


def test_rls_hides_other_households(household: Any, other_household: Any, make_policy: Any) -> None:
    policy = make_policy()
    assert Policy.objects.filter(id=policy.id).exists()
    with tenancy.tenant_context(other_household["tenant"].id):
        assert Policy.objects.count() == 0
        with pytest.raises(DatabaseError):
            with transaction.atomic():
                Policy.unscoped.bulk_create(
                    [
                        Policy(
                            tenant_id=household["tenant"].id,
                            policy_type="motor",
                            treatment="protection",
                            insurer_name="x",
                            proposer_person_id=policy.proposer_person_id,
                            original_start_date=D(2026, 1, 1),
                        )
                    ]
                )


def test_append_only_tables(household: Any, make_policy: Any) -> None:
    policy = make_policy(policy_type="ulip", treatment="savings", ledger_account_id=_account())
    event = PolicyEvent.objects.create(
        policy=policy, kind="survival_benefit", occurred_on=D(2026, 1, 2)
    )
    value = PolicyValue.objects.create(
        policy=policy,
        value_kind="fund",
        amount=Decimal("5"),
        as_of_date=D(2026, 1, 2),
        source="owner_entry",
    )
    claim = Claim.objects.create(
        policy=policy, event_date=D(2026, 1, 2), claim_kind="cashless", claimed_amount=Decimal("1")
    )
    cevent = ClaimEvent.objects.create(claim=claim, kind="filed", occurred_on=D(2026, 1, 2))
    for row in (event, value, cevent):
        with pytest.raises(DatabaseError), transaction.atomic():
            type(row).objects.filter(id=row.id).update(created_by="someone")
        with pytest.raises(DatabaseError), transaction.atomic():
            type(row).objects.filter(id=row.id).delete()


def _account() -> Any:
    from pfm.ledger.infrastructure.models import LedgerAccount

    return LedgerAccount.objects.create(code="POL-X", name="Policy asset", type="asset").id


def test_nominee_shares_must_total_100(household: Any, make_policy: Any) -> None:
    policy = make_policy()
    with pytest.raises(DatabaseError), transaction.atomic():
        PolicyNominee.objects.create(policy=policy, display_name="A", share_percent=Decimal("60"))
        connection.check_constraints()
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    with transaction.atomic():
        PolicyNominee.objects.create(policy=policy, display_name="A", share_percent=Decimal("60"))
        PolicyNominee.objects.create(policy=policy, display_name="B", share_percent=Decimal("40"))
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert PolicyNominee.objects.filter(policy=policy).count() == 2


def test_closing_event_is_terminal(household: Any, make_policy: Any) -> None:
    policy = make_policy()
    PolicyEvent.objects.create(policy=policy, kind="lapse_confirmed", occurred_on=D(2026, 3, 1))
    PolicyEvent.objects.create(policy=policy, kind="revived", occurred_on=D(2026, 4, 1))
    PolicyEvent.objects.create(policy=policy, kind="matured", occurred_on=D(2026, 5, 1))
    with pytest.raises(DatabaseError, match="policy_closed"), transaction.atomic():
        PolicyEvent.objects.create(policy=policy, kind="revived", occurred_on=D(2026, 6, 1))


def test_policy_checks(household: Any, make_policy: Any) -> None:
    bad: list[dict[str, Any]] = [
        {"policy_type": "ulip", "treatment": "protection"},
        {"policy_type": "ulip", "treatment": "savings"},  # no ledger account
        {"provider_kind": "employer"},  # needs a condition
        {"term_end_date": D(2025, 1, 1)},
        {"sum_assured": Decimal("-1")},
    ]
    for change in bad:
        with pytest.raises(IntegrityError), transaction.atomic():
            make_policy(**change)
    make_policy(provider_kind="employer", condition_text="valid while employed")


def test_policy_number_unique_per_term(household: Any, make_policy: Any) -> None:
    make_policy(number_index=b"x" * 32)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_policy(number_index=b"x" * 32)
    make_policy(
        number_index=b"x" * 32, term_start_date=D(2027, 1, 1), term_end_date=D(2027, 12, 31)
    )


def test_premium_payment_needs_a_posted_entry(
    household: Any, accounts: Any, make_policy: Any, owner_person: Any
) -> None:
    policy = make_policy()
    due = PremiumDue.objects.create(
        policy=policy, period_label="2026-27", due_date=D(2026, 12, 15), amount=Decimal("1000")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        PremiumPayment.objects.create(
            due=due,
            entry_id=None,
            amount=Decimal("1000"),
            payer_person_id=owner_person.id,
            matched_by="owner",
        )
    from pfm.ledger.infrastructure.models import JournalEntry

    draft = JournalEntry.objects.create(
        entry_date=D(2026, 12, 15),
        description="draft",
        kind="expense",
        source_type="owner_entry",
        created_by="t",
    )
    with pytest.raises(DatabaseError, match="entry_not_posted"), transaction.atomic():
        PremiumPayment.objects.create(
            due=due,
            entry_id=draft.id,
            amount=Decimal("1000"),
            payer_person_id=owner_person.id,
            matched_by="owner",
        )
    entry = post_entry(
        D(2026, 12, 15), [(accounts["expenses"], "D", "1000"), (accounts["hdfc"], "C", "1000")]
    )
    payment = PremiumPayment.objects.create(
        due=due,
        entry_id=entry.id,
        amount=Decimal("1000"),
        payer_person_id=owner_person.id,
        matched_by="owner",
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        PremiumPayment.objects.create(
            due=due,
            entry_id=entry.id,
            amount=Decimal("1000"),
            payer_person_id=owner_person.id,
            matched_by="auto",
        )
    PremiumPayment.objects.filter(id=payment.id).update(
        voided_at=dt.datetime(2026, 12, 16, tzinfo=dt.UTC), void_reason="wrong match"
    )
    PremiumPayment.objects.create(
        due=due,
        entry_id=entry.id,
        amount=Decimal("1000"),
        payer_person_id=owner_person.id,
        matched_by="owner",
    )


def test_duplicate_due_and_claim_subject_checks(household: Any, make_policy: Any) -> None:
    import uuid

    policy = make_policy()
    PremiumDue.objects.create(
        policy=policy, period_label="p", due_date=D(2026, 1, 1), amount=Decimal(1)
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        PremiumDue.objects.create(
            policy=policy, period_label="p", due_date=D(2026, 1, 1), amount=Decimal(1)
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Claim.objects.create(
            policy=policy,
            person_id=policy.proposer_person_id,
            asset_id=uuid.uuid4(),
            event_date=D(2026, 1, 1),
            claim_kind="cashless",
            claimed_amount=Decimal(1),
        )
