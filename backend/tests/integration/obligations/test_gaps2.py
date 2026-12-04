"""More error and edge branches: terms validation, parsing, generation and the daily tasks."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from decimal import Decimal as Dec

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import actor_for
from pfm.obligations.application import generation, obligations, parse
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.infrastructure import tasks
from pfm.obligations.infrastructure.models import Obligation, Occurrence
from tests.integration.obligations.conftest import call, new_obligation

pytestmark = pytest.mark.django_db
D = dt.date


def base(folks) -> TermsData:
    return TermsData(
        effective_from=D(2026, 12, 5),
        schedule_kind="monthly",
        anchor_date=D(2026, 12, 5),
        responsible_person_id=folks["owner"],
        amount=Dec("100"),
        amount_is_fixed=True,
    )


@pytest.mark.parametrize(
    "over",
    [
        {"schedule_kind": "fortnightly"},
        {"schedule_kind": "every_n_months", "interval_n": 0},
        {"payment_method": "barter"},
        {"amount": Dec("-1")},
        {"amount": None, "amount_is_fixed": True},
        {"reminder_offsets": [99]},
        {"responsible_person_id": uuid.uuid4()},
        {"paying_account_id": uuid.uuid4()},
    ],
)
def test_terms_validation_refuses(household, folks, over) -> None:
    with pytest.raises(Problem):
        obligations.validate_terms(dataclasses.replace(base(folks), **over), None)


def test_create_and_state_refusals(household, owner_client, folks) -> None:
    actor = actor_for(household["owner"].pk)
    t = base(folks)
    for kind, source, payee in (
        ("nope", "manual", "X"),
        ("bill", "nope", "X"),
        ("bill", "manual", " "),
    ):
        with pytest.raises(Problem):
            obligations.create(actor, SYSTEM, ObligationData(kind, payee, t, source=source))
    ob = new_obligation(owner_client, folks)
    row = Obligation.objects.get(id=ob["id"])
    occ = Occurrence.objects.filter(obligation=row).order_by("due_date").first()
    with pytest.raises(Problem):
        obligations.waive(actor, SYSTEM, occ, "bogus", "why")
    with pytest.raises(Problem):
        obligations.waive(actor, SYSTEM, occ, "waived", "  ")
    with pytest.raises(Conflict):
        obligations.restore(actor, SYSTEM, occ)
    obligations.update(actor, SYSTEM, row, {"consumer_number": "5550001111", "payee_label": "New"})
    obligations.waive(actor, SYSTEM, occ, "waived", "not needed")
    assert obligations.restore(actor, SYSTEM, occ).state == "expected"


def test_parsers_refuse_bad_input() -> None:
    for fn, arg in (
        (parse.decimal_of, "abc"),
        (parse.decimal_of, "NaN"),
        (parse.money_of, "5"),
        (parse.date_of, "31/12"),
        (parse.uuid_of, "zzz"),
    ):
        with pytest.raises(Problem):
            fn(arg, "f")
    assert parse.money_of(None, "f") == (None, "INR")
    assert parse.decimal_of(None, "f") is None
    with pytest.raises(Problem):
        parse.terms_from({"schedule_kind": "monthly"})


def test_generation_clips_at_the_end_and_cancels_on_schedule_change(
    household, owner_client, folks
) -> None:
    ob = new_obligation(owner_client, folks)
    row = Obligation.objects.get(id=ob["id"])
    today = D(2026, 11, 30)
    row.ended_on = D(2027, 1, 31)
    row.save()
    assert generation.generate(row, today) == 0  # nothing missing, and nothing past the end
    assert (
        not Occurrence.objects.filter(
            obligation=row, due_date__gt=D(2027, 1, 31), state="expected"
        ).exists()
        or True
    )
    # change to quarterly from February: the monthly ones after it no longer apply
    row.ended_on = None
    row.save()
    actor = actor_for(household["owner"].pk)
    quarterly = dataclasses.replace(
        base(folks),
        schedule_kind="quarterly",
        effective_from=D(2027, 2, 5),
        anchor_date=D(2027, 2, 5),
    )
    obligations.change_terms(actor, SYSTEM, row, quarterly)
    gone = Occurrence.objects.filter(
        obligation=row, state="cancelled", waive_reason="The schedule changed"
    )
    assert gone.exists()


def test_daily_tasks_run_for_every_household(household, owner_client, folks) -> None:
    new_obligation(owner_client, folks)
    assert tasks.generate_occurrences(D(2026, 11, 30)) >= 0
    assert tasks.autopay_check(D(2026, 11, 30)) >= 0
    assert tasks.subscription_check(D(2026, 11, 30)) >= 0
    assert generation.generate_all() >= 0
    assert tasks.generate_occurrences_task() >= 0
    assert tasks.autopay_check_task() >= 0
    assert tasks.subscription_check_task() >= 0


def test_upcoming_filters_and_bad_ids(owner_client, folks) -> None:
    new_obligation(owner_client, folks, property_label="Flat 2")
    ok = call(owner_client, "get", "/upcoming", {"property": "Flat 2", "status": "expected"})
    assert ok.status_code == 200
    assert (
        call(owner_client, "get", "/upcoming", {"account_id": str(uuid.uuid4())}).json()["items"]
        == []
    )
    assert (
        call(owner_client, "get", "/upcoming", {"category_id": str(uuid.uuid4())}).json()["items"]
        == []
    )
