"""T062: US3 scenarios 1 to 7, fees, idempotent matching and outside transfers."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import transfers
from pfm.accounts.infrastructure.models import TransferMatch, TransferProposal
from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import Category, EntryReference, JournalEntry, LedgerAccount
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


def tx(client: APIClient, kind: str, date: str, amount: str, **extra: Any) -> dict[str, Any]:
    body = {
        "kind": kind,
        "date": date,
        "description": extra.pop("description", "Entry"),
        "amount": inr(amount),
        **extra,
    }
    response = post(client, "/transactions", body)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def get(client: APIClient, url: str) -> Any:
    return client.get(f"/api/v1{url}")


def results(client: APIClient, url: str) -> list[dict[str, Any]]:
    response = get(client, url)
    assert response.status_code == 200, response.json()
    return response.json()["results"]  # type: ignore[no-any-return]


def total(code: str) -> str:
    account = LedgerAccount.objects.get(code=code)
    return queries.account_balance(account).as_string()


def sent(
    client: APIClient,
    pair: dict[str, Any],
    date: str = "2026-11-05",
    amount: str = "10000.00",
    **x: Any,
) -> dict[str, Any]:
    return tx(client, "expense", date, amount, from_account_id=pair["out"], **x)


def received(
    client: APIClient,
    pair: dict[str, Any],
    date: str = "2026-11-06",
    amount: str = "10000.00",
    **x: Any,
) -> dict[str, Any]:
    return tx(client, "income", date, amount, to_account_id=pair["in"], **x)


def open_proposals(client: APIClient) -> list[dict[str, Any]]:
    return results(client, "/transfer-proposals")


def test_scenario_1_a_pair_is_proposed_with_its_reasons(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    sent(owner_client, pair, description="To SBI Savings")
    received(owner_client, pair)
    outcome = transfers.run_matching()
    assert (outcome.proposed, outcome.auto_linked) == (1, 0)
    [proposal] = open_proposals(owner_client)
    codes = [r["code"] for r in proposal["reasons"]]
    assert codes == ["same_amount", "days_apart", "narration_match", "sole_candidate"]
    assert proposal["outflow"]["account"]["nickname"] == "HDFC Savings"
    assert proposal["inflow"]["current_classification"] == "income"
    assert proposal["fee_difference"] is None and proposal["competing_proposal_ids"] == []


def test_scenario_2_confirming_links_reclassifies_and_nets_income_and_expense(
    owner_client: APIClient, pair: dict[str, Any], household: Any
) -> None:
    sent(owner_client, pair)
    received(owner_client, pair)
    assert (total("SYS-HOUSEHOLD-EXPENSES"), total("SYS-HOUSEHOLD-INCOME")) == (
        "10000.00",
        "10000.00",
    )
    transfers.run_matching()
    [proposal] = open_proposals(owner_client)
    done = post(owner_client, f"/transfer-proposals/{proposal['id']}/confirm")
    assert done.status_code == 201, done.json()
    match = done.json()
    assert match["method"] == "proposal" and len(match["reclassification_entry_ids"]) == 2
    # SC-003: a confirmed transfer adds nothing to income or spending
    assert (total("SYS-HOUSEHOLD-EXPENSES"), total("SYS-HOUSEHOLD-INCOME")) == ("0.00", "0.00")
    assert total("SYS-TRANSFER-IN-TRANSIT") == "0.00"
    assert open_proposals(owner_client) == []
    assert [m["id"] for m in results(owner_client, "/transfer-matches")] == [match["id"]]
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"confirm", "link_counterpart", "reclassify"} <= actions
    assert post(owner_client, f"/transfer-proposals/{proposal['id']}/dismiss").status_code == 409


def test_a_fee_difference_is_posted_as_transfer_fees_and_reversed_on_unlink(
    owner_client: APIClient, pair: dict[str, Any], household: Any
) -> None:
    sent(owner_client, pair)
    received(owner_client, pair, amount="9990.00")
    transfers.run_matching()
    [proposal] = open_proposals(owner_client)
    assert proposal["fee_difference"] == inr("10.00")
    assert proposal["reasons"][0] == {"code": "fee_difference", "value": "10.00"}
    match = post(owner_client, f"/transfer-proposals/{proposal['id']}/confirm").json()
    assert match["fee_entry_id"]
    assert total("SYS-HOUSEHOLD-EXPENSES") == "10.00" and total("SYS-TRANSFER-IN-TRANSIT") == "0.00"
    fee = JournalEntry.objects.get(id=match["fee_entry_id"])
    fees = Category.objects.get(kind="expense", name="Transfer fees")
    assert fee.lines.filter(tags__category=fees).exists()
    unlink = post(owner_client, f"/transfer-matches/{match['id']}/unlink", {"reason": "Wrong pair"})
    assert unlink.status_code == 200 and unlink.json()["state"] == "unlinked"
    assert total("SYS-HOUSEHOLD-EXPENSES") == "0.00"  # the fee entry was reversed
    assert JournalEntry.objects.filter(reverses_entry_id=match["fee_entry_id"]).count() == 1
    event = TransferMatch.objects.get(id=match["id"]).events.get(action="unlinked")
    assert event.fee_reversal_entry_id and event.unlink_entry_link_id
    # scenario 4: both sides go back to waiting, and are proposed again
    transfers.run_matching()
    assert len(open_proposals(owner_client)) == 1
    assert results(owner_client, "/transfer-matches") == []
    assert len(results(owner_client, "/transfer-matches?state=unlinked")) == 1


def test_unlinking_needs_a_key_and_a_repeat_reverses_nothing_twice(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    sent(owner_client, pair, amount="5000.00")
    received(owner_client, pair, amount="4990.00")
    transfers.run_matching()
    match = post(
        owner_client, f"/transfer-proposals/{open_proposals(owner_client)[0]['id']}/confirm"
    ).json()
    url = f"/api/v1/transfer-matches/{match['id']}/unlink"
    assert owner_client.post(url, {"reason": "again"}, format="json").status_code == 400
    first = owner_client.post(
        url, {"reason": "again"}, format="json", HTTP_IDEMPOTENCY_KEY="unlink-key-0000001"
    )
    repeat = owner_client.post(
        url, {"reason": "again"}, format="json", HTTP_IDEMPOTENCY_KEY="unlink-key-0000001"
    )
    assert first.status_code == repeat.status_code == 200 and first.json() == repeat.json()
    assert JournalEntry.objects.filter(reverses_entry_id=match["fee_entry_id"]).count() == 1
    assert (
        post(
            owner_client, f"/transfer-matches/{match['id']}/unlink", {"reason": "twice"}
        ).status_code
        == 409
    )
    assert (
        post(owner_client, f"/transfer-matches/{match['id']}/unlink", {"reason": "x"}).status_code
        == 400
    )


def test_matching_is_idempotent_and_a_dismissed_pair_is_never_proposed_again(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    sent(owner_client, pair)
    received(owner_client, pair)
    transfers.run_matching()
    transfers.run_matching()
    assert TransferProposal.objects.count() == 1
    [proposal] = open_proposals(owner_client)
    assert post(owner_client, f"/transfer-proposals/{proposal['id']}/dismiss").status_code == 200
    transfers.run_matching()
    assert open_proposals(owner_client) == [] and TransferProposal.objects.count() == 1
    assert len(results(owner_client, "/transfer-proposals?state=dismissed")) == 1


def test_scenario_3_competing_candidates_are_all_offered_and_none_is_linked(
    owner_client: APIClient, pair: dict[str, Any], register: Any
) -> None:
    other = register(nickname="ICICI Savings", institution_code="ICICI", last4="2468").json()
    sent(owner_client, pair, amount="5000.00", description="UPI/412345678901/x")
    received(owner_client, pair, amount="5000.00", description="UPI/412345678901/y")
    tx(
        owner_client,
        "income",
        "2026-11-06",
        "5000.00",
        to_account_id=other["ledger_account_id"],
        description="UPI/412345678901/z",
    )
    outcome = transfers.run_matching()
    assert (outcome.proposed, outcome.auto_linked) == (2, 0)
    proposals = open_proposals(owner_client)
    assert all(len(p["competing_proposal_ids"]) == 1 for p in proposals)
    assert all("sole_candidate" not in [r["code"] for r in p["reasons"]] for p in proposals)
    first, second = proposals
    assert post(owner_client, f"/transfer-proposals/{first['id']}/confirm").status_code == 201
    assert [p["id"] for p in results(owner_client, "/transfer-proposals?state=stale")] == [
        second["id"]
    ]
    again = post(owner_client, f"/transfer-proposals/{second['id']}/confirm")
    assert again.status_code == 409 and again.json()["code"] == "proposal_closed"


def test_bulk_confirm_reports_each_outcome(
    owner_client: APIClient, pair: dict[str, Any], register: Any
) -> None:
    other = register(nickname="ICICI Savings", institution_code="ICICI", last4="2468").json()
    sent(owner_client, pair, amount="3000.00")
    received(owner_client, pair, amount="3000.00")
    tx(owner_client, "expense", "2026-11-10", "700.00", from_account_id=pair["out"])
    tx(owner_client, "income", "2026-11-10", "700.00", to_account_id=other["ledger_account_id"])
    transfers.run_matching()
    ids = [p["id"] for p in open_proposals(owner_client)]
    assert len(ids) == 2
    missing = "00000000-0000-7000-8000-000000000000"
    done = post(
        owner_client, "/transfer-proposals/bulk-confirm", {"proposal_ids": [*ids, ids[0], missing]}
    )
    assert done.status_code == 200
    outcomes = [o["outcome"] for o in done.json()]
    assert outcomes == ["linked", "linked", "stale", "failed"]
    assert (
        done.json()[3]["problem"]["code"] == "not_visible"
        or done.json()[3]["problem"]["status"] == 404
    )
    assert (
        post(owner_client, "/transfer-proposals/bulk-confirm", {"proposal_ids": []}).status_code
        == 400
    )


def test_scenario_5_a_card_bill_and_an_atm_withdrawal_are_proposed_as_transfers(
    owner_client: APIClient, pair: dict[str, Any], register: Any
) -> None:
    card = register(
        type="credit_card",
        institution_code="ICICI",
        nickname="ICICI Card",
        last4="9999",
        opening_balance=inr("8000.00"),
        credit_limit=inr("150000.00"),
        card_network="visa",
    ).json()
    wallet = register(
        type="cash_wallet", institution_code=None, nickname="Wallet", opening_balance=inr("0.00")
    ).json()
    sent(owner_client, pair, amount="8000.00", date="2026-11-10", description="ICICI card bill")
    tx(
        owner_client,
        "income",
        "2026-11-11",
        "8000.00",
        to_account_id=card["ledger_account_id"],
        description="Payment received",
    )
    sent(owner_client, pair, amount="2000.00", date="2026-11-12", description="ATM withdrawal")
    tx(
        owner_client,
        "income",
        "2026-11-12",
        "2000.00",
        to_account_id=wallet["ledger_account_id"],
        description="Cash in hand",
    )
    transfers.run_matching()
    names = sorted(
        (p["outflow"]["account"]["nickname"], p["inflow"]["account"]["nickname"])
        for p in open_proposals(owner_client)
    )
    assert names == [("HDFC Savings", "ICICI Card"), ("HDFC Savings", "Wallet")]
    for p in open_proposals(owner_client):
        assert post(owner_client, f"/transfer-proposals/{p['id']}/confirm").status_code == 201
    assert total("SYS-HOUSEHOLD-EXPENSES") == "0.00" and total("SYS-HOUSEHOLD-INCOME") == "0.00"
    balance = get(owner_client, f"/financial-accounts/{card['id']}").json()
    assert balance["balance"] == inr("0.00")  # the card's outstanding fell by what was paid


def test_scenario_7_a_sole_pair_with_the_same_reference_is_linked_automatically(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    sent(owner_client, pair, description="UPI/412345678901/Savings")
    received(owner_client, pair, description="UPI/412345678901/From HDFC")
    outcome = transfers.run_matching()
    assert (outcome.proposed, outcome.auto_linked) == (0, 1)
    assert open_proposals(owner_client) == []
    review = results(owner_client, "/transfer-matches?method=auto&reviewed=false")
    assert len(review) == 1 and review[0]["method"] == "auto"
    assert EntryReference.objects.filter(value="412345678901", source="extracted").count() == 2
    kept = post(owner_client, f"/transfer-matches/{review[0]['id']}/review")
    assert kept.status_code == 200 and kept.json()["reviewed_at"]
    assert post(owner_client, f"/transfer-matches/{review[0]['id']}/review").status_code == 200
    assert results(owner_client, "/transfer-matches?method=auto&reviewed=false") == []
    assert len(results(owner_client, "/transfer-matches?reviewed=true")) == 1
    assert (
        post(
            owner_client, f"/transfer-matches/{review[0]['id']}/unlink", {"reason": "not mine"}
        ).status_code
        == 200
    )
    assert post(owner_client, f"/transfer-matches/{review[0]['id']}/review").status_code == 409


def test_a_reference_typed_when_recording_is_kept_and_can_auto_link(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    sent(owner_client, pair, reference="utr 77-88")
    received(owner_client, pair, reference="UTR7788")
    assert EntryReference.objects.filter(value="UTR7788", source="owner").count() == 2
    assert transfers.run_matching().auto_linked == 1


def test_manual_linking_accepts_a_wide_gap_and_explains_what_is_wrong(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    out = sent(owner_client, pair, date="2026-11-01", description="Cheque")
    inn = received(owner_client, pair, date="2026-11-20", amount="9990.00")
    transfers.run_matching()
    assert open_proposals(owner_client) == []  # outside the three-day window
    refused = post(
        owner_client,
        "/transfer-matches",
        {"outflow_entry_id": inn["id"], "inflow_entry_id": out["id"]},
    )
    assert refused.status_code == 422 and refused.json()["code"] == "direction_mismatch"
    ok = post(
        owner_client,
        "/transfer-matches",
        {"outflow_entry_id": out["id"], "inflow_entry_id": inn["id"]},
    )
    assert ok.status_code == 201 and ok.json()["method"] == "manual" and ok.json()["fee_entry_id"]
    again = post(
        owner_client,
        "/transfer-matches",
        {"outflow_entry_id": out["id"], "inflow_entry_id": inn["id"]},
    )
    assert again.status_code == 409 and again.json()["code"] == "already_linked"


def test_manual_linking_refusals(
    owner_client: APIClient, pair: dict[str, Any], accounts: dict[str, Any]
) -> None:
    out = sent(owner_client, pair)
    more = received(owner_client, pair, amount="10500.00")
    plain = tx(owner_client, "expense", "2026-11-05", "50.00", from_account_id=pair["out"])
    ledger_only = tx(
        owner_client, "income", "2026-11-05", "50.00", to_account_id=str(accounts["hdfc"].id)
    )
    link = "/transfer-matches"
    assert (
        post(
            owner_client, link, {"outflow_entry_id": out["id"], "inflow_entry_id": more["id"]}
        ).json()["code"]
        == "amount_mismatch"
    )
    assert (
        post(
            owner_client,
            link,
            {"outflow_entry_id": out["id"], "inflow_entry_id": ledger_only["id"]},
        ).json()["code"]
        == "not_own_accounts"
    )
    same = tx(owner_client, "income", "2026-11-05", "50.00", to_account_id=pair["out"])
    assert (
        post(
            owner_client, link, {"outflow_entry_id": plain["id"], "inflow_entry_id": same["id"]}
        ).json()["code"]
        == "same_account"
    )
    assert post(owner_client, link, {"outflow_entry_id": out["id"]}).status_code == 400


def test_scenario_6_money_to_an_untracked_account_is_classified_not_proposed(
    owner_client: APIClient, pair: dict[str, Any], folks: dict[str, Any]
) -> None:
    gift = tx(
        owner_client,
        "transfer",
        "2026-11-08",
        "2000.00",
        from_account_id=pair["out"],
        description="To brother",
    )
    loan = tx(
        owner_client,
        "transfer",
        "2026-11-09",
        "5000.00",
        from_account_id=pair["out"],
        description="Loan to Asha",
    )
    borrowed = tx(
        owner_client,
        "transfer",
        "2026-11-10",
        "7000.00",
        to_account_id=pair["in"],
        description="From Ravi",
    )
    transfers.run_matching()
    assert open_proposals(owner_client) == []
    waiting = results(owner_client, "/outside-transfers")
    assert {w["entry_id"] for w in waiting} == {gift["id"], loan["id"], borrowed["id"]}
    expense_category = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    income_category = Category.objects.filter(kind="income", is_uncategorised=False).first()
    url = "/outside-transfers/{}/classify"
    bad = post(owner_client, url.format(gift["id"]), {"choice": "gift_given"})
    assert bad.status_code == 422 and bad.json()["code"] == "category_required"
    bad = post(owner_client, url.format(loan["id"]), {"choice": "loan_given"})
    assert bad.status_code == 422 and bad.json()["code"] == "person_required"
    wrong = post(
        owner_client,
        url.format(gift["id"]),
        {"choice": "income", "category_id": str(income_category.id)},
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "direction_mismatch"
    assert (
        post(
            owner_client,
            url.format(gift["id"]),
            {"choice": "gift_given", "category_id": str(expense_category.id)},
        ).status_code
        == 201
    )
    assert total("SYS-HOUSEHOLD-EXPENSES") == "2000.00"
    assert (
        post(
            owner_client,
            url.format(loan["id"]),
            {"choice": "loan_given", "person_id": str(folks["friend"])},
        ).status_code
        == 201
    )
    assert total("SYS-RECEIVABLES") == "5000.00"
    # a loan received moves Transfer in transit to Payables to persons: both are system liabilities
    assert (
        post(
            owner_client,
            url.format(borrowed["id"]),
            {"choice": "loan_received", "person_id": str(folks["friend"])},
        ).status_code
        == 201
    )
    assert total("SYS-PAYABLES") == "7000.00" and total("SYS-TRANSFER-IN-TRANSIT") == "0.00"
    assert results(owner_client, "/outside-transfers") == []
    again = post(
        owner_client,
        url.format(gift["id"]),
        {"choice": "gift_given", "category_id": str(expense_category.id)},
    )
    assert again.status_code == 409 and again.json()["code"] == "already_classified"
    assert (
        post(
            owner_client,
            url.format("00000000-0000-7000-8000-000000000000"),
            {"choice": "income", "category_id": str(income_category.id)},
        ).status_code
        == 404
    )
    assert "classify" in set(AuditRecord.objects.values_list("action", flat=True))


def test_an_entry_with_an_open_proposal_cannot_be_classified(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    out = tx(owner_client, "transfer", "2026-11-05", "4000.00", from_account_id=pair["out"])
    tx(owner_client, "transfer", "2026-11-05", "4000.00", to_account_id=pair["in"])
    transfers.run_matching()
    assert len(open_proposals(owner_client)) == 1
    assert results(owner_client, "/outside-transfers") == []
    category = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    refused = post(
        owner_client,
        f"/outside-transfers/{out['id']}/classify",
        {"choice": "expense", "category_id": str(category.id)},
    )
    assert refused.status_code == 409 and refused.json()["code"] == "open_proposal_exists"
    assert (
        post(
            owner_client, f"/transfer-proposals/{open_proposals(owner_client)[0]['id']}/confirm"
        ).status_code
        == 201
    )
    assert total("SYS-TRANSFER-IN-TRANSIT") == "0.00"


def test_refresh_queues_matching_and_a_posting_remembers_its_reference(
    owner_client: APIClient,
    pair: dict[str, Any],
    django_capture_on_commit_callbacks: Any,
    settings: Any,
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        entry = sent(owner_client, pair, description="NEFT HDFCN52026110512345 to SBI")
    assert callbacks
    assert EntryReference.objects.get(entry_id=entry["id"]).kind == "utr"
    received(owner_client, pair, description="Received NEFT HDFCN52026110512345")
    with django_capture_on_commit_callbacks(execute=True):
        assert post(owner_client, "/transfer-proposals/refresh").status_code == 202
    assert TransferMatch.objects.filter(method="auto").count() == 1


def test_queueing_never_breaks_a_posting_when_the_broker_is_down(
    owner_client: APIClient,
    pair: dict[str, Any],
    django_capture_on_commit_callbacks: Any,
    settings: Any,
    monkeypatch: Any,
) -> None:
    from pfm.accounts.infrastructure import tasks

    def fail(*args: Any, **kwargs: Any) -> None:
        raise OSError("no broker")

    settings.CELERY_TASK_ALWAYS_EAGER = False
    monkeypatch.setattr(tasks.run_transfer_matching, "delay", fail)
    with django_capture_on_commit_callbacks(execute=True):
        sent(owner_client, pair)
    settings.CELERY_TASK_ALWAYS_EAGER = True
    assert tasks.sweep_transfer_matching() >= 0


def test_members_can_see_but_not_change_transfers(
    owner_client: APIClient, pair: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    sent(owner_client, pair)
    received(owner_client, pair)
    transfers.run_matching()
    proposal = open_proposals(owner_client)[0]
    assert results(client, "/transfer-proposals") == []  # the member holds neither account
    assert post(client, f"/transfer-proposals/{proposal['id']}/confirm").status_code == 403
    assert post(client, f"/transfer-proposals/{proposal['id']}/dismiss").status_code == 403
    assert (
        post(
            client, "/transfer-proposals/bulk-confirm", {"proposal_ids": [proposal["id"]]}
        ).status_code
        == 403
    )
    assert (
        post(
            client,
            "/transfer-matches",
            {
                "outflow_entry_id": proposal["outflow"]["entry_id"],
                "inflow_entry_id": proposal["inflow"]["entry_id"],
            },
        ).status_code
        == 403
    )
    assert results(client, "/outside-transfers") == []
    match_id = post(owner_client, f"/transfer-proposals/{proposal['id']}/confirm").json()["id"]
    assert results(client, "/transfer-matches") == []
    assert post(client, f"/transfer-matches/{match_id}/review").status_code == 403
    assert (
        post(client, f"/transfer-matches/{match_id}/unlink", {"reason": "nope"}).status_code == 403
    )
    category = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    assert (
        post(
            client,
            f"/outside-transfers/{proposal['outflow']['entry_id']}/classify",
            {"choice": "expense", "category_id": str(category.id)},
        ).status_code
        == 403
    )
    assert get(client, "/transfer-proposals?state=bogus").status_code == 422
    assert get(client, "/transfer-matches?method=bogus").status_code in (400, 422)
    assert get(client, "/transfer-matches?reviewed=maybe").status_code == 400
    assert get(client, "/transfer-matches?state=bogus").status_code in (400, 422)
