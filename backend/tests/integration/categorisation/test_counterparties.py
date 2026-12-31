"""Spec 024: UPI ids on people and accounts, detection, associations and balances.

Everything here is invented: people, UPI ids, narrations and amounts.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from itertools import count
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from pfm.accounts.application import upi_ids
from pfm.audit.application.services import SYSTEM
from pfm.audit.infrastructure.models import AuditRecord
from pfm.categorisation.application import associations, engine, payees
from pfm.categorisation.application.facts import EntryFacts
from pfm.categorisation.infrastructure.models import EntryAssociation, EntryPayee, Payee, PayeeAlias
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.documents.infrastructure.models import Document
from pfm.identity.application.membership import actor_for
from pfm.ingestion.infrastructure.models import ExtractedLine, Import

pytestmark = pytest.mark.django_db
_keys = count(1)


def call(client: APIClient, method: str, url: str, body: Any = None) -> Any:
    kw: dict[str, Any] = {}
    if method in ("post", "put", "patch"):
        kw["HTTP_IDEMPOTENCY_KEY"] = f"k24-{next(_keys):016d}"
    fn = getattr(client, method)
    return (
        fn(f"/api/v1{url}", body, format="json", **kw)
        if body is not None
        else fn(f"/api/v1{url}", **kw)
    )


def facts_for(entry: Any, vpa: str | None = None, name: str | None = None) -> EntryFacts:
    return EntryFacts(entry.id, entry.description, name, vpa, bool(vpa))


def person(name: str = "Sample Person", **kw: Any) -> Payee:
    return Payee.objects.create(name=name, **kw)


@pytest.fixture
def read_statement(register: Any) -> Any:
    """Record what a statement said about an entry (UPI payee and id), on a tracked account."""
    account_id = uuid.UUID(register(nickname="Statement account", last4="4321").json()["id"])

    def read(entry: Any, vpa: str, name: str, direction: str = "debit") -> None:
        document = Document.objects.create(
            sha256=f"{next(_keys):064x}",
            media_type="application/pdf",
            size_bytes=1,
            storage_key=f"k/{next(_keys)}",
            wrapped_data_key=b"w",
            created_by="1",
        )
        imp = Import.objects.create(
            document_id=document.id, state="posted", account_id=account_id, reader_key="x"
        )
        ExtractedLine.objects.create(
            import_obj=imp,
            ordinal=next(_keys),
            line_date=dt.date(2026, 11, 3),
            narration=entry.description,
            description=entry.description,
            amount=Decimal("100.00"),
            direction=direction,
            entry_id=entry.id,
            upi_status="parsed",
            upi={"vpa": vpa, "payee": name},
        )

    return read


# ------------------------------------------------------------------ UPI ids
def test_a_payment_to_a_known_upi_id_is_attached_to_that_person(poster: Any) -> None:
    ana = person("Ana Sample")
    upi_ids.add_to_payee(ana.id, " Ana.S@OkBank ", SYSTEM)
    entry = poster("UPI to ana")
    assert payees.resolve(facts_for(entry, "ANA.S@OKBANK", "A Sample")) == ana
    assert payees.resolve(facts_for(entry, "ANA.S@OKBANK")) == ana  # idempotent
    assert upi_ids.find("ana.s@okbank").value == "ana.s@okbank"


def test_a_new_upi_id_creates_a_person_and_a_upi_record(poster: Any) -> None:
    entry = poster("UPI to ben")
    ben = payees.resolve(facts_for(entry, "ben@okbank", "Ben Sample"))
    assert ben is not None and upi_ids.find("ben@okbank").payee_id == ben.id
    # a second name seen with the same UPI id joins the same person
    other = poster("UPI to ben again")
    assert payees.resolve(facts_for(other, "BEN@okbank", "B Sample")) == ben


def test_an_older_vpa_alias_is_copied_to_a_upi_record_on_first_use(poster: Any) -> None:
    old = person("Old Sample")
    PayeeAlias.objects.create(payee=old, kind="vpa", value_normalised="OLD@OKBANK")
    assert upi_ids.find("old@okbank") is None
    entry = poster("UPI to old")
    assert payees.resolve(facts_for(entry, "old@okbank")) == old
    assert upi_ids.find("old@okbank").payee_id == old.id
    assert payees.find_upi_id("") is None


def test_a_payment_to_an_own_account_upi_id_has_no_person(
    poster: Any, owner_client: APIClient, folks: Any, register: Any
) -> None:
    own = register(nickname="Own savings").json()
    resp = call(
        owner_client, "post", f"/financial-accounts/{own['id']}/upi-ids", {"value": "Me@Bank"}
    )
    assert resp.status_code == 201 and resp.json()["value"] == "me@bank"
    entry = poster("UPI to myself")
    assert payees.resolve(facts_for(entry, "ME@BANK", "Me")) is None
    row = EntryPayee.objects.get(entry_id=entry.id)
    assert row.payee_id is None and row.source == payees.OWN_ACCOUNT


def test_the_engine_still_runs_for_an_own_account_payment(poster: Any) -> None:
    entry = poster("UPI to nobody x@y")
    assert engine.categorise_entry(entry.id)  # no crash on the new branch


def test_validation_conflicts_and_moves(
    poster: Any, owner_client: APIClient, register: Any
) -> None:
    ana, bob = person("Ana Sample"), person("Bob Sample")
    own = register(nickname="Own").json()
    url = f"/payees/{ana.id}/upi-ids"
    assert call(owner_client, "post", url, {"value": "not valid"}).status_code == 422
    created = call(owner_client, "post", url, {"value": "ana@bank"})
    assert created.status_code == 201
    dup = call(owner_client, "post", f"/payees/{bob.id}/upi-ids", {"value": "ANA@bank"})
    assert dup.status_code == 409 and "payees list" in dup.json()["detail"]
    held = call(
        owner_client, "post", f"/financial-accounts/{own['id']}/upi-ids", {"value": "ana@bank"}
    )
    assert held.status_code == 409
    uid = created.json()["id"]
    assert call(owner_client, "patch", f"/upi-ids/{uid}", {}).status_code == 422
    assert call(owner_client, "patch", f"/upi-ids/{uid}", {"payee_id": str(bob.id)}).json()[
        "payee_id"
    ] == str(bob.id)
    moved = call(owner_client, "patch", f"/upi-ids/{uid}", {"account_id": own["id"]})
    assert moved.json()["account_id"] == own["id"] and moved.json()["payee_id"] is None
    clash = call(
        owner_client, "post", f"/financial-accounts/{own['id']}/upi-ids", {"value": "ana@bank"}
    )
    assert clash.status_code == 409 and "one of your accounts" in clash.json()["detail"]
    assert call(owner_client, "delete", f"/upi-ids/{uid}").status_code == 204
    assert call(owner_client, "delete", f"/upi-ids/{uid}").status_code == 404
    kinds = set(AuditRecord.objects.filter(object_type="upi_id").values_list("action", flat=True))
    assert {"create", "move", "delete"} <= kinds


def test_race_on_a_new_upi_id_is_a_conflict(monkeypatch: Any, household: Any) -> None:
    ana = person()
    monkeypatch.setattr(upi_ids, "_unused", lambda key: None)  # both requests passed the check
    upi_ids.add_to_payee(ana.id, "dup@bank", SYSTEM)
    with pytest.raises(Conflict):
        upi_ids.add_to_payee(ana.id, "dup@bank", SYSTEM)


def test_ensure_for_payee_ignores_blank_and_long_values(household: Any) -> None:
    ana = person()
    assert upi_ids.ensure_for_payee(ana.id, "  ") is None
    assert upi_ids.ensure_for_payee(ana.id, "x" * 130 + "@bank") is None


def test_account_endpoints_respect_owner_and_visibility(
    owner_client: APIClient, member: Any, register: Any, folks: Any
) -> None:
    own = register(nickname="Own").json()
    created = call(
        owner_client, "post", f"/financial-accounts/{own['id']}/upi-ids", {"value": "z@bank"}
    ).json()
    client, _ = member
    assert call(
        client, "post", f"/financial-accounts/{own['id']}/upi-ids", {"value": "q@bank"}
    ).status_code in (403, 404)
    listed = call(owner_client, "get", f"/financial-accounts/{own['id']}/upi-ids").json()
    assert [r["value"] for r in listed["results"]] == ["z@bank"]
    other = register(nickname="Other", last4="9999").json()
    assert (
        call(
            owner_client, "delete", f"/financial-accounts/{other['id']}/upi-ids/{created['id']}"
        ).status_code
        == 404
    )
    assert call(
        client, "delete", f"/financial-accounts/{own['id']}/upi-ids/{created['id']}"
    ).status_code in (403, 404)
    assert (
        call(
            owner_client, "delete", f"/financial-accounts/{own['id']}/upi-ids/{created['id']}"
        ).status_code
        == 204
    )
    assert (
        call(owner_client, "get", f"/financial-accounts/{own['id']}/upi-ids").json()["results"]
        == []
    )


def test_members_cannot_edit_people_or_upi_ids(member: Any) -> None:
    client, _ = member
    ana = person()
    assert call(client, "patch", f"/payees/{ana.id}", {"roles": ["friend"]}).status_code == 403
    assert call(client, "post", f"/payees/{ana.id}/upi-ids", {"value": "a@b"}).status_code == 403
    assert call(client, "post", "/payees/seed", {}).status_code == 403
    assert call(client, "get", "/payees?page=1").status_code == 200
    assert call(client, "get", f"/payees/{ana.id}/balance").status_code == 200


# ------------------------------------------------------------------ people
def test_edit_roles_notes_name_and_audit(owner_client: APIClient) -> None:
    ana = person("Ana Sample")
    r = call(
        owner_client,
        "patch",
        f"/payees/{ana.id}",
        {
            "name": " Ana S ",
            "roles": ["Friend", "friend", "Lender"],
            "notes": "met at work",
            "is_person": True,
        },
    )
    body = r.json()
    assert (
        body["name"] == "Ana S"
        and body["roles"] == ["friend", "lender"]
        and body["notes"] == "met at work"
    )
    assert call(owner_client, "patch", f"/payees/{ana.id}", {"name": " "}).status_code == 422
    assert call(owner_client, "patch", f"/payees/{ana.id}", {"roles": "friend"}).status_code == 422
    assert (
        call(
            owner_client, "patch", f"/payees/{ana.id}", {"roles": [f"r{i}" for i in range(13)]}
        ).status_code
        == 422
    )
    assert AuditRecord.objects.filter(object_type="payee", action="update").count() == 1


def test_list_page_searches_sorts_filters_and_pages(poster: Any, owner_client: APIClient) -> None:
    ana = payees.resolve(facts_for(poster("a1", date="2026-11-01"), "ana@bank", "Ana Sample"))
    payees.resolve(facts_for(poster("a2", date="2026-11-09"), "ana@bank", "A Sample"))
    bob = payees.resolve(facts_for(poster("b1", date="2026-11-20"), "bob@bank", "Bob Sample"))
    quiet = person("Quiet Sample", roles=["rent"])
    assert ana and bob
    page = call(owner_client, "get", "/payees?ordering=-entries").json()
    assert page["count"] == 3
    assert [p["name"] for p in page["results"]][:2] == ["Ana Sample", "Bob Sample"]
    first = page["results"][0]
    assert first["entry_count"] == 2 and first["last_seen"] == "2026-11-09"
    assert first["upi_ids"][0]["value"] == "ana@bank"
    assert "a sample" in first["name_variants"] or "A SAMPLE" in first["name_variants"]
    by_seen = call(owner_client, "get", "/payees?ordering=-last_seen&page_size=1&page=1").json()
    assert by_seen["results"][0]["name"] == "Bob Sample" and by_seen["count"] == 3
    oldest = call(owner_client, "get", "/payees?ordering=last_seen").json()["results"]
    assert oldest[0]["name"] == "Ana Sample" and oldest[-1]["name"] == "Quiet Sample"
    assert [
        p["name"] for p in call(owner_client, "get", "/payees?search=bob@").json()["results"]
    ] == ["Bob Sample"]
    assert [
        p["name"] for p in call(owner_client, "get", "/payees?search=a sample").json()["results"]
    ] == ["Ana Sample"]
    assert [p["id"] for p in call(owner_client, "get", "/payees?role=RENT").json()["results"]] == [
        str(quiet.id)
    ]
    assert call(owner_client, "get", "/payees?only_with_entries=true").json()["count"] == 2
    assert (
        call(owner_client, "get", "/payees?ordering=name&page_size=999").json()["page_size"] == 200
    )
    assert (
        call(owner_client, "get", "/payees?ordering=-name").json()["results"][0]["name"]
        == "Quiet Sample"
    )
    assert call(owner_client, "get", "/payees?ordering=bogus").status_code == 422
    assert call(owner_client, "get", "/payees?page=x").status_code == 422
    legacy = call(owner_client, "get", "/payees").json()
    assert set(legacy) == {"results"} and len(legacy["results"]) == 3
    detail = call(owner_client, "get", f"/payees/{ana.id}").json()
    assert detail["entry_count"] == 2 and detail["last_seen"] == "2026-11-09"
    assert call(owner_client, "get", f"/payees/{uuid.uuid4()}").status_code == 404


def test_list_page_uses_a_fixed_number_of_queries(poster: Any, owner_client: APIClient) -> None:
    def run() -> int:
        with CaptureQueriesContext(connection) as ctx:
            assert call(owner_client, "get", "/payees?page=1&page_size=50").status_code == 200
        return len(ctx)

    def add(i: int) -> None:
        p = payees.resolve(facts_for(poster(f"seed {i}"), f"p{i}@bank", f"Person {i}"))
        assert p is not None
        loan = poster(f"loan {i}")
        associations.create(_owner(), loan.id, {"payee_id": p.id, "kind": "lent"}, SYSTEM)

    for i in range(2):
        add(i)
    small = run()
    for i in range(2, 12):
        add(i)
    assert run() == small  # does not grow with the number of people


def _owner() -> Any:
    from pfm.identity.application import membership

    return membership.owner_actor()


def test_entries_of_a_person_are_paged_with_their_parts(
    poster: Any, owner_client: APIClient, read_statement: Any
) -> None:
    e1 = poster("UPI one", amount="100.00", date="2026-11-01")
    read_statement(e1, "ana@bank", "Ana Sample")
    ana = payees.resolve(facts_for(e1, "ana@bank", "Ana Sample"))
    e2 = poster("UPI two", amount="50.00", date="2026-11-05")
    payees.resolve(facts_for(e2, "ana@bank"))
    associations.create(
        _owner(), e1.id, {"payee_id": ana.id, "kind": "lent", "amount": "60"}, SYSTEM
    )
    page = call(owner_client, "get", f"/payees/{ana.id}/entries?page_size=1").json()
    assert page["count"] == 2 and page["results"][0]["narration"] == "UPI two"
    second = call(owner_client, "get", f"/payees/{ana.id}/entries?page_size=1&page=2").json()[
        "results"
    ][0]
    assert second["direction"] == "out" and second["associations"][0]["kind"] == "lent"
    assert second["amount"] == "100.0000" and page["results"][0]["direction"] is None
    assert call(owner_client, "get", f"/payees/{uuid.uuid4()}/entries").status_code == 404


def test_merge_moves_upi_ids_roles_and_associations_and_undo_restores(
    poster: Any, owner_client: APIClient
) -> None:
    a, b = person("Ana", roles=["friend"]), person("A. Sample", roles=["lender", "friend"])
    upi_ids.add_to_payee(b.id, "b@bank", SYSTEM)
    entry = poster("x")
    associations.create(_owner(), entry.id, {"payee_id": b.id, "kind": "gift"}, SYSTEM)
    merged = call(owner_client, "post", f"/payees/{b.id}/merge", {"into_payee_id": str(a.id)})
    assert merged.status_code == 201
    a.refresh_from_db()
    assert a.roles == ["friend", "lender"]
    assert upi_ids.find("b@bank").payee_id == a.id
    assert EntryAssociation.objects.get(entry_id=entry.id).payee_id == a.id
    assert (
        call(
            owner_client, "post", f"/payees/{a.id}/merge", {"into_payee_id": str(a.id)}
        ).status_code
        == 409
    )
    undone = call(owner_client, "post", f"/payees/merges/{merged.json()['merge_id']}/undo")
    assert undone.status_code == 204
    a.refresh_from_db()
    assert a.roles == ["friend"] and upi_ids.find("b@bank").payee_id == b.id
    assert EntryAssociation.objects.get(entry_id=entry.id).payee_id == b.id


# ------------------------------------------------------------------ rescan and seed
def test_rescan_attaches_entries_to_the_new_holder(
    poster: Any, owner_client: APIClient, register: Any, read_statement: Any
) -> None:
    e1, e2 = poster("first"), poster("second")
    for e in (e1, e2):
        read_statement(e, "Zed@Bank", "Zed Sample")
    ana = person("Ana")
    uid = upi_ids.add_to_payee(ana.id, "zed@bank", SYSTEM)
    r = call(owner_client, "post", f"/upi-ids/{uid.id}/rescan").json()
    assert r == {"entries": 2, "changed": 2}
    assert payees.current_payee(e1.id) == ana
    assert call(owner_client, "post", f"/upi-ids/{uid.id}/rescan").json()["changed"] == 0
    own = register(nickname="Mine").json()
    call(owner_client, "patch", f"/upi-ids/{uid.id}", {"account_id": own["id"]})
    r = call(owner_client, "post", f"/upi-ids/{uid.id}/rescan").json()
    assert r["changed"] == 2 and payees.current_payee(e1.id) is None
    assert (
        EntryPayee.objects.filter(entry_id=e1.id).order_by("-version").first().source == "own_acct"
    )


def test_rescan_leaves_a_person_the_owner_chose_by_hand(
    poster: Any, owner_client: APIClient, register: Any, read_statement: Any
) -> None:
    mine, theirs = poster("hand"), poster("auto")
    for e in (mine, theirs):
        read_statement(e, "kit@bank", "Kit Sample")
    chosen, holder = person("Chosen"), person("Holder")
    payees._write(mine.id, chosen, "owner")
    payees._write(theirs.id, chosen, "auto")
    uid = upi_ids.add_to_payee(holder.id, "kit@bank", SYSTEM)
    r = call(owner_client, "post", f"/upi-ids/{uid.id}/rescan").json()
    assert r == {"entries": 2, "changed": 1}
    assert payees.current_payee(mine.id) == chosen and payees.current_payee(theirs.id) == holder
    own = register(nickname="Mine").json()
    call(owner_client, "patch", f"/upi-ids/{uid.id}", {"account_id": own["id"]})
    r = call(owner_client, "post", f"/upi-ids/{uid.id}/rescan").json()
    assert r["changed"] == 2 and payees.current_payee(mine.id) is None


def test_undo_leaves_a_upi_id_that_moved_on_and_keeps_later_roles(
    owner_client: APIClient, register: Any
) -> None:
    a, b = person("Ana", roles=["friend"]), person("Bea", roles=["lender"])
    kept = upi_ids.add_to_payee(b.id, "bea@bank", SYSTEM)
    back = upi_ids.add_to_payee(b.id, "bea2@bank", SYSTEM)
    merged = call(owner_client, "post", f"/payees/{b.id}/merge", {"into_payee_id": str(a.id)})
    own = register(nickname="Mine").json()
    call(owner_client, "patch", f"/upi-ids/{kept.id}", {"account_id": own["id"]})
    call(owner_client, "patch", f"/payees/{a.id}", {"roles": ["friend", "lender", "tutor"]})
    undone = call(owner_client, "post", f"/payees/merges/{merged.json()['merge_id']}/undo")
    assert undone.status_code == 204
    kept.refresh_from_db()
    assert kept.payee_id is None and str(kept.account_id) == own["id"]
    assert upi_ids.find("bea2@bank").payee_id == b.id and back.id
    a.refresh_from_db()
    assert a.roles == ["friend", "tutor"]


def test_seed_refuses_a_limit_that_is_not_a_number(owner_client: APIClient) -> None:
    assert call(owner_client, "post", "/payees/seed", {"limit": "many"}).status_code == 422


def test_seed_creates_people_grouped_by_upi_id_and_is_idempotent(
    poster: Any, owner_client: APIClient, read_statement: Any
) -> None:
    for desc, vpa, name in [
        ("s1", "kay@bank", "Kay Sample"),
        ("s2", "kay@bank", "K Sample"),
        ("s3", "lee@bank", "Lee Sample"),
    ]:
        read_statement(poster(desc), vpa, name)
    done = call(owner_client, "post", "/payees/seed", {"limit": 2}).json()
    assert done["read"] == 2 and done["remaining"] == 1
    done = call(owner_client, "post", "/payees/seed", {}).json()
    assert done == {"read": 1, "people_created": 1, "remaining": 0}
    assert Payee.objects.count() == 2
    assert call(owner_client, "post", "/payees/seed", {}).json()["read"] == 0


# ------------------------------------------------------------------ associations and balance
def test_several_meanings_for_one_payment_and_portions(
    poster: Any, owner_client: APIClient
) -> None:
    ana = person("Ana")
    entry = poster("UPI 1000", amount="1000.00")
    url = f"/entries/{entry.id}/associations"
    first = call(
        owner_client,
        "post",
        url,
        {"payee_id": str(ana.id), "kind": "repaid_to_me", "amount": "600", "note": "part loan"},
    )
    assert first.status_code == 201 and first.json()["moves_balance"] is True
    second = call(
        owner_client, "post", url, {"payee_id": str(ana.id), "kind": "shared_cost", "amount": "400"}
    )
    assert second.status_code == 201 and second.json()["moves_balance"] is False
    assert (
        call(
            owner_client, "post", url, {"payee_id": str(ana.id), "kind": "gift", "amount": "1"}
        ).status_code
        == 422
    )
    assert [a["kind"] for a in call(owner_client, "get", url).json()["results"]] == [
        "repaid_to_me",
        "shared_cost",
    ]
    aid = first.json()["id"]
    assert call(owner_client, "patch", f"/associations/{aid}", {"amount": "700"}).status_code == 422
    changed = call(
        owner_client,
        "patch",
        f"/associations/{aid}",
        {"amount": "500", "kind": "lent", "note": None},
    )
    assert (
        changed.status_code == 200
        and changed.json()["kind"] == "lent"
        and changed.json()["note"] == ""
    )
    assert (
        call(owner_client, "patch", f"/associations/{aid}", {"kind": "nonsense"}).status_code == 422
    )
    assert call(owner_client, "delete", f"/associations/{aid}").status_code == 204
    assert call(owner_client, "delete", f"/associations/{aid}").status_code == 404
    assert poster  # the narration is untouched
    entry.refresh_from_db()
    assert entry.description == "UPI 1000"
    assert AuditRecord.objects.filter(object_type="entry_association").count() == 4


def test_association_validation(poster: Any, owner_client: APIClient) -> None:
    ana = person("Ana")
    entry = poster("x", amount="100.00")
    url = f"/entries/{entry.id}/associations"
    ok = {"payee_id": str(ana.id), "kind": "gift"}
    assert call(owner_client, "post", url, {**ok, "kind": "nope"}).status_code == 422
    assert call(owner_client, "post", url, {"kind": "gift"}).status_code == 422
    assert call(owner_client, "post", url, {**ok, "amount": "abc"}).status_code == 422
    assert call(owner_client, "post", url, {**ok, "amount": "-5"}).status_code == 422
    assert call(owner_client, "post", url, {**ok, "amount": "NaN"}).status_code == 422
    assert (
        call(owner_client, "post", f"/entries/{uuid.uuid4()}/associations", ok).status_code == 404
    )
    assert call(owner_client, "post", url, ok).status_code == 201  # all of it
    assert call(owner_client, "post", url, {**ok, "amount": "5"}).status_code == 422  # all + part
    with pytest.raises(NotVisible):
        associations._check_fit(uuid.uuid4(), [Decimal("1")], None)


def test_running_balance_with_a_person(poster: Any, owner_client: APIClient) -> None:
    ana = person("Ana", roles=["borrower"])
    lent = poster("lend", amount="1000.00", date="2026-10-01")
    back = poster("back", amount="300.00", date="2026-10-20", kind="income")
    meal = poster("meal", amount="80.00", date="2026-10-25")
    for entry, kind in ((lent, "lent"), (back, "repaid_to_me"), (meal, "shared_cost")):
        associations.create(_owner(), entry.id, {"payee_id": ana.id, "kind": kind}, SYSTEM)
    detail = call(owner_client, "get", f"/payees/{ana.id}/balance").json()
    assert detail["balance"] == "700.0000" and detail["direction"] == "they_owe_you"
    assert [(r["kind"], r["running"]) for r in detail["rows"]] == [
        ("lent", "1000.0000"),
        ("repaid_to_me", "700.0000"),
    ]
    listed = call(owner_client, "get", "/payees?page=1").json()["results"][0]
    assert listed["balance"] == {
        "amount": "700.0000",
        "currency": "INR",
        "direction": "they_owe_you",
    }
    bob = person("Bob")
    assert associations.balances([bob.id]) == {}
    empty = call(owner_client, "get", f"/payees/{bob.id}/balance").json()
    assert empty["balance"] is None and empty["direction"] == "settled" and empty["rows"] == []
    owed = poster("lend2", amount="100.00")
    associations.create(_owner(), owed.id, {"payee_id": bob.id, "kind": "borrowed"}, SYSTEM)
    assert associations.balances([bob.id])[bob.id]["direction"] == "you_owe_them"
    paid = poster("lend3", amount="100.00")
    associations.create(_owner(), paid.id, {"payee_id": bob.id, "kind": "repaid_by_me"}, SYSTEM)
    assert associations.balances([bob.id])[bob.id]["direction"] == "settled"


def test_mixed_currencies_give_an_unknown_balance(poster: Any, monkeypatch: Any) -> None:
    from dataclasses import replace

    ana = person("Ana")
    one, two = poster("one"), poster("two")
    for entry in (one, two):
        associations.create(_owner(), entry.id, {"payee_id": ana.id, "kind": "lent"}, SYSTEM)
    real = associations.entry_info

    def mixed(ids: Any) -> Any:
        got = real(ids)
        return {k: (replace(v, currency="USD") if k == two.id else v) for k, v in got.items()}

    monkeypatch.setattr(associations, "entry_info", mixed)
    got = associations.balances([ana.id])[ana.id]
    assert got == {"amount": None, "currency": None, "direction": "unknown"}
    detail = associations.balance_detail(ana.id)
    assert detail["direction"] == "unknown" and detail["balance"] is None
    assert all(r["running"] is None for r in detail["rows"])


def test_a_member_sees_only_entries_they_may_see(poster: Any, member: Any) -> None:
    client, _ = member
    ana = payees.resolve(facts_for(poster("hidden from member"), "hid@bank", "Hid Sample"))
    got = call(client, "get", "/payees?page=1").json()["results"]
    assert got[0]["id"] == str(ana.id) and got[0]["entry_count"] == 0
    assert call(client, "get", f"/payees/{ana.id}/entries").json()["count"] == 0
    assert call(client, "post", f"/entries/{uuid.uuid4()}/associations", {}).status_code == 403
    with pytest.raises(NotVisible):
        associations.for_entry(actor_for(client.handler._force_user.pk), uuid.uuid4())
    with pytest.raises(Problem):
        payees.update_payee(ana, {"roles": 3}, SYSTEM)


def test_small_edge_cases(poster: Any, owner_client: APIClient) -> None:
    ana = person("Ana")
    # a payment with nothing to name anyone
    blank = poster("   ")
    assert payees.resolve(EntryFacts(blank.id, "", None, None, False)) is None
    # notes alone leave roles and name untouched
    only = call(owner_client, "patch", f"/payees/{ana.id}", {"notes": "hello"}).json()
    assert only["notes"] == "hello" and only["roles"] == [] and only["name"] == "Ana"
    entry = poster("part", amount="100.00")
    made = call(
        owner_client,
        "post",
        f"/entries/{entry.id}/associations",
        {"payee_id": str(ana.id), "kind": "gift", "amount": "40"},
    )
    changed = call(owner_client, "patch", f"/associations/{made.json()['id']}", {"note": "again"})
    assert changed.json()["note"] == "again" and changed.json()["amount"] == "40.0000"
    # a body that is not an object
    assert call(owner_client, "post", "/payees/seed", [1]).status_code == 422
    # unknown and repeated merge undo
    assert call(owner_client, "post", f"/payees/merges/{uuid.uuid4()}/undo").status_code == 404
    other = person("Other")
    merged = call(owner_client, "post", f"/payees/{other.id}/merge", {"into_payee_id": str(ana.id)})
    undo = f"/payees/merges/{merged.json()['merge_id']}/undo"
    assert call(owner_client, "post", undo).status_code == 204
    assert call(owner_client, "post", undo).status_code == 409


def test_owner_says_who_an_entry_was_with(poster: Any, owner_client: APIClient) -> None:
    entry = poster("UPI-SAMPLE SHOP")
    url = f"/entries/{entry.id}/payee"
    known = person("Sample Shop")

    assert call(owner_client, "get", url).json() == {"payee_id": None, "payee_name": None}
    linked = call(owner_client, "put", url, {"payee_id": str(known.id)})
    assert linked.json() == {"payee_id": str(known.id), "payee_name": "Sample Shop"}
    # The same name, typed again, reuses the payee; a new name adds one.
    assert call(owner_client, "put", url, {"name": "  sample   shop "}).json()["payee_id"] == str(
        known.id
    )
    added = call(owner_client, "put", url, {"name": "Another Sample"}).json()
    assert added["payee_name"] == "Another Sample"
    assert Payee.objects.filter(name="Another Sample").count() == 1
    assert call(owner_client, "put", url, {}).json()["payee_id"] is None
    # Every change is a new version, so the history is kept, and audited.
    assert EntryPayee.objects.filter(entry_id=entry.id, source="owner").count() == 4
    assert AuditRecord.objects.filter(object_id=str(entry.id), object_type="entry_payee").exists()


def test_only_the_owner_links_a_payee(poster: Any, member: tuple[APIClient, Any]) -> None:
    member_client, _ = member
    entry = poster("UPI-SAMPLE SHOP")
    url = f"/entries/{entry.id}/payee"
    assert call(member_client, "put", url, {"name": "Nobody"}).status_code in (403, 404)
    assert not Payee.objects.filter(name="Nobody").exists()
