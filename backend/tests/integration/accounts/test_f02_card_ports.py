"""T109: the F02 amendments the cards module relies on."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest

from pfm.accounts.application import accounts as account_service
from pfm.accounts.application import card_port
from pfm.accounts.application import events as account_events
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.infrastructure import repositories
from pfm.audit.application.services import SYSTEM
from pfm.common import close_blockers
from pfm.common.problems import Conflict, NotVisible
from pfm.identity.application.membership import actor_for
from tests.integration.accounts.conftest import post
from tests.integration.cards import conftest as cards_conftest
from tests.integration.cards.conftest import make_card, pay

bank, card, spouse = cards_conftest.bank, cards_conftest.card, cards_conftest.spouse
folks = cards_conftest.folks

pytestmark = pytest.mark.django_db


def test_registering_and_linking_publish_events(owner_client, folks, bank) -> None:
    kinds = (
        account_events.AccountRegistered,
        account_events.TransferLinked,
        account_events.TransferUnlinked,
    )
    with cards_conftest.capture(*kinds) as seen:
        made = make_card(owner_client, folks, "Evt", "7777", "5000.00")
        [registered] = [e for e in seen if isinstance(e, account_events.AccountRegistered)]
        assert (str(registered.account_id), registered.type, str(registered.limit)) == (
            made["id"],
            "credit_card",
            "5000.00",
        )
        pay(owner_client, bank, made, "2026-11-20", "100.00")
        [linked] = [e for e in seen if isinstance(e, account_events.TransferLinked)]
        assert {str(a) for a in linked.account_ids} == {made["id"], bank["id"]}
        match = owner_client.get("/api/v1/transfer-matches").json()["results"][0]
        unlinking = post(
            owner_client, f"/transfer-matches/{match['id']}/unlink", {"reason": "Wrong pair"}
        )
        assert unlinking.status_code == 200
        [unlinked] = [e for e in seen if isinstance(e, account_events.TransferUnlinked)]
        assert {str(a) for a in unlinked.account_ids} == {made["id"], bank["id"]}


def test_additional_viewers_see_the_account_and_losing_them_hides_it(
    owner_client, card, spouse
) -> None:
    client, person = spouse
    account = repositories.account_by_id(uuid.UUID(card["id"]))
    assert client.get(f"/api/v1/financial-accounts/{card['id']}").status_code == 404
    card_port.set_viewers(SYSTEM, account.id, [person], "add-on holder")
    assert client.get(f"/api/v1/financial-accounts/{card['id']}").status_code == 200
    card_port.set_viewers(SYSTEM, account.id, [person], "again")  # unchanged: nothing to do
    card_port.set_viewers(SYSTEM, account.id, [], "closed")
    assert client.get(f"/api/v1/financial-accounts/{card['id']}").status_code == 404
    with pytest.raises(NotVisible):
        card_port.set_viewers(SYSTEM, uuid.uuid4(), [], "x")


def test_closing_asks_every_blocker_and_closes_otherwise(
    owner_client, card, household, spouse
) -> None:
    owner = actor_for(household["owner"].pk)
    account = repositories.account_by_id(uuid.UUID(card["id"]))
    saved = list(close_blockers._blockers)  # the composition root registered the cards blocker
    close_blockers.register(lambda account_id: ["a thing is still open"])
    try:
        with pytest.raises(Conflict, match="a thing is still open"):
            account_service.close_account(owner, SYSTEM, account, dt.date(2026, 11, 30))
    finally:
        close_blockers.clear()
        for blocker in saved:
            close_blockers.register(blocker)
    member = actor_for(spouse[0].handler._force_user.pk)
    with pytest.raises(OwnerOnly):
        account_service.close_account(member, SYSTEM, account, dt.date(2026, 11, 30))
    done = account_service.close_account(owner, SYSTEM, account, dt.date(2026, 11, 30))
    assert (done.state, done.close_date) == ("closed", dt.date(2026, 11, 30))
