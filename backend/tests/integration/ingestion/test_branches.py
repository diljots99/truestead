"""Branches the workflow tests do not reach: refusals, edge inputs, background entry points."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.ingestion.application import (
    ai_reading,
    alerts,
    assistant,
    collection,
    corrections,
    mailboxes,
    posting,
    review,
    reviews,
)
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.infrastructure import tasks
from pfm.ingestion.infrastructure.models import ExtractedLine, Import
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


@pytest.fixture
def member_actor(member: Any) -> Any:
    from pfm.identity.application.membership import actor_for

    return actor_for(member[1].user_id)


def test_corrections_refusals(submit: Any, hdfc: Any, actor: Any, member_actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    line = ExtractedLine.objects.filter(import_obj=imp).first()
    assert line is not None
    with pytest.raises(OwnerOnly):
        corrections.correct(imp.id, {"amount": "1"}, "r", member_actor, AUDIT, line_id=line.id)
    with pytest.raises(Problem, match="why"):
        corrections.correct(imp.id, {"amount": "1"}, " ", actor, AUDIT, line_id=line.id)
    with pytest.raises(NotVisible):
        corrections.correct(uuid.uuid4(), {"amount": "1"}, "r", actor, AUDIT)
    for bad in (
        {"amount": "abc"},
        {"amount": ""},
        {"direction": "sideways"},
        {"line_date": "nope"},
        {"bogus": 1},
    ):
        with pytest.raises(Problem):
            corrections.correct(imp.id, bad, "r", actor, AUDIT, line_id=line.id)
    same = corrections.correct(
        imp.id, {"amount": str(line.amount)}, "no change", actor, AUDIT, line_id=line.id
    )
    assert same.state == "ready"
    cleared = corrections.correct(imp.id, {"opening_balance": ""}, "unread", actor, AUDIT)
    assert cleared.state == "needs_review"
    dated = corrections.correct(
        imp.id, {"period_start": "2026-10-01", "opening_balance": "10000.00"}, "r", actor, AUDIT
    )
    assert dated.state == "ready"
    posting.post_import(imp.id, actor, AUDIT)
    with pytest.raises(Conflict):
        corrections.correct(imp.id, {"amount": "1"}, "r", actor, AUDIT, line_id=line.id)


def test_review_refusals(submit: Any, hdfc: Any, actor: Any, member_actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    with pytest.raises(OwnerOnly):
        review.choose_account(imp.id, uuid.UUID(hdfc["id"]), member_actor, AUDIT)
    with pytest.raises(OwnerOnly):
        review.confirm(imp.id, "opening_gap", member_actor, AUDIT)
    with pytest.raises(OwnerOnly):
        review.decide_match(imp.id, uuid.uuid4(), "confirm", member_actor, AUDIT)
    with pytest.raises(NotVisible):
        review.decide_match(imp.id, uuid.uuid4(), "confirm", actor, AUDIT)
    with pytest.raises(NotVisible):
        review.choose_account(uuid.uuid4(), uuid.UUID(hdfc["id"]), actor, AUDIT)
    with pytest.raises(NotVisible):
        review.choose_account(imp.id, uuid.uuid4(), actor, AUDIT)
    with pytest.raises(NotVisible):
        review.confirm(imp.id, "scanned_uncertain", actor, AUDIT)
    posting.post_import(imp.id, actor, AUDIT)
    with pytest.raises(Conflict):
        review.confirm(imp.id, "opening_gap", actor, AUDIT)
    with pytest.raises(posting.NotReady):
        posting.rerun(imp.id, AUDIT)  # a posted import is not read again
    with pytest.raises(Problem):
        posting.undo_import(imp.id, actor, AUDIT, " ")
    with pytest.raises(NotVisible):
        posting.post_import(uuid.uuid4(), actor, AUDIT)


def test_an_import_left_half_read_can_be_read_again(submit: Any, actor: Any, hdfc: Any) -> None:
    imp = submit(gen.statement(KEY, last4="9999")).imp
    type(imp).objects.filter(id=imp.id).update(state="received")  # a read cut short
    again = posting.rerun(imp.id, AUDIT)
    assert again.state == "needs_review"  # read again from the start


def test_posting_refuses_what_is_not_ready(submit: Any, actor: Any, hdfc: Any) -> None:
    waiting = submit(gen.statement(KEY, last4="9999")).imp  # no such account
    assert waiting.state == "needs_review"
    with pytest.raises(posting.NotReady):
        posting.post_import(waiting.id, actor, AUDIT)
    with pytest.raises(posting.NotReady):
        posting.undo_import(waiting.id, actor, AUDIT, "why")
    assert posting.auto_post(waiting.id, actor).state == "needs_review"
    ready = submit(gen.statement("sbi.bank_account.pdf", last4="1234"), "sbi.pdf").imp
    assert ready.state == "needs_review"  # an SBI statement has no SBI account here


def test_background_entry_points(submit: Any, hdfc: Any, household: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    assert tasks.process_import(str(household["tenant"].id), str(imp.id)) in ("ready", "posted")
    mailboxes.set_client_factory(None)
    assert tasks.collect_mail() == 0


def test_mailbox_scope_update_and_refusals(actor: Any, member_actor: Any) -> None:
    kwargs: dict[str, Any] = dict(
        provider="gmail",
        address="a@b.test",
        credential_kind="oauth_refresh",
        credential="rt",
        start_date=dt.date(2026, 10, 1),
        senders=[{"sender_address": "s@bank.test"}],
    )
    with pytest.raises(OwnerOnly):
        mailboxes.connect(member_actor, AUDIT, **kwargs)
    with pytest.raises(Problem):
        mailboxes.connect(actor, AUDIT, **{**kwargs, "provider": "aol"})
    with pytest.raises(Problem):
        mailboxes.connect(actor, AUDIT, **{**kwargs, "credential": " "})
    with pytest.raises(Problem):
        mailboxes.connect(
            actor,
            AUDIT,
            **{**kwargs, "senders": [{"sender_address": "s@bank.test", "accepts": "x"}]},
        )
    box = mailboxes.connect(actor, AUDIT, **kwargs)
    mid = uuid.UUID(box["id"])
    with pytest.raises(OwnerOnly):
        mailboxes.update_scope(member_actor, AUDIT, mid)
    with pytest.raises(OwnerOnly):
        mailboxes.disconnect(member_actor, AUDIT, mid)
    with pytest.raises(NotVisible):
        mailboxes.update_scope(actor, AUDIT, uuid.uuid4())
    out = mailboxes.update_scope(
        actor,
        AUDIT,
        mid,
        folders=["Statements"],
        credential="new-token",
        senders=[{"sender_address": "t@bank.test", "accepts": "both"}],
    )
    assert [s["sender_address"] for s in out["senders"]] == ["t@bank.test"] and out["folders"] == [
        "Statements"
    ]
    assert (
        mailboxes.credential_of(
            __import__(
                "pfm.ingestion.infrastructure.models", fromlist=["x"]
            ).MailboxConnection.objects.get()
        )
        == "new-token"
    )
    assert (
        type(
            mailboxes.client_for(
                __import__(
                    "pfm.ingestion.infrastructure.models", fromlist=["x"]
                ).MailboxConnection.objects.get()
            )
        ).__name__
        == "GmailClient"
    )
    mailboxes.disconnect(actor, AUDIT, mid)
    with pytest.raises(Problem, match="disconnected"):
        mailboxes.update_scope(actor, AUDIT, mid)
    assert collection.collect(mid, AUDIT, actor) == []
    with pytest.raises(NotVisible):
        collection.collect(uuid.uuid4(), AUDIT, actor)


def test_assistant_grant_rules(actor: Any, member_actor: Any, household: Any) -> None:
    with pytest.raises(assistant.OwnerOnly):
        assistant.create_grant(member_actor, AUDIT, client_name="x", scopes=["readers:read"])
    for bad in (
        {"scopes": []},
        {"scopes": ["ledger:read"]},
        {"redaction_level": "none"},
        {"days": 0},
    ):
        args: dict[str, Any] = {"client_name": "x", "scopes": ["readers:read"], **bad}
        with pytest.raises(Problem):
            assistant.create_grant(actor, AUDIT, **args)
    grant, token = assistant.create_grant(actor, AUDIT, client_name="", scopes=["readers:read"])
    assert grant.client_name == "Assistant"
    assert assistant.tenant_of("nonsense") is None and assistant.tenant_of("tsa_zz.x") is None
    assert assistant.authenticate(token).id == grant.id
    with pytest.raises(assistant.Revoked):
        assistant.authenticate(token + "x")
    with pytest.raises(assistant.Forbidden):
        assistant.require(grant, "readers:submit", "submit_reader")
    for _ in range(assistant.RATE_PER_MINUTE):
        assistant.require(grant, "readers:read", "list_readers")
    with pytest.raises(assistant.TooMany):
        assistant.require(grant, "readers:read", "list_readers")
    with pytest.raises(assistant.OwnerOnly):
        assistant.revoke(member_actor, AUDIT, grant.id)
    with pytest.raises(NotVisible):
        assistant.revoke(actor, AUDIT, uuid.uuid4())
    assistant.revoke(actor, AUDIT, grant.id)
    assistant.revoke(actor, AUDIT, grant.id)  # revoking twice changes nothing
    with pytest.raises(assistant.Revoked):
        assistant.authenticate(token)
    with pytest.raises(NotVisible):
        assistant.get_reader(uuid.uuid4())
    with pytest.raises(NotVisible):
        assistant.rerun_import(grant, uuid.uuid4())
    with pytest.raises(NotVisible):
        assistant.statement_layout(grant, uuid.uuid4())
    assert assistant.reader_schema_doc()["schema"]["title"].startswith("Truestead")


def test_ai_reading_configuration_rules(actor: Any, member_actor: Any) -> None:
    with pytest.raises(OwnerOnly):
        ai_reading.configure(member_actor, AUDIT, enabled_=False, provider="anthropic", model="m")
    with pytest.raises(OwnerOnly):
        ai_reading.remove(member_actor, AUDIT)
    with pytest.raises(Problem):
        ai_reading.configure(actor, AUDIT, enabled_=False, provider="nope", model="m")
    with pytest.raises(Problem):
        ai_reading.configure(actor, AUDIT, enabled_=False, provider="openai_compatible", model="m")
    with pytest.raises(Problem):
        ai_reading.configure(actor, AUDIT, enabled_=True, provider="anthropic", model="m")
    out = ai_reading.configure(
        actor,
        AUDIT,
        enabled_=True,
        provider="openai_compatible",
        model="m",
        api_key="k",
        base_url="http://x/v1",
    )
    assert out["key_set"] and ai_reading.enabled()
    row = ai_reading._setting()
    assert type(ai_reading._reader(row)).__name__ == "OpenAiCompatibleReader"  # type: ignore[arg-type]
    ai_reading.configure(actor, AUDIT, enabled_=True, provider="anthropic", model="m")
    assert type(ai_reading._reader(ai_reading._setting())).__name__ == "AnthropicReader"  # type: ignore[arg-type]
    extraction = ai_reading.parse_reply(
        'x {"period_start":"2026-10-01","period_end":"2026-10-31","opening_balance":"1,000.00",'
        '"closing_balance":"990.00","account_last4":"12345678","lines":[{"date":"2026-10-02",'
        '"narration":"A","amount":"10.00","direction":"debit","balance":"990.00"},'
        '{"date":null,"narration":"B","amount":"-5","direction":"debit"}]} y'
    )
    assert (
        extraction.fields["account_last4"] == "5678"
        and len(extraction.lines) == 1
        and extraction.problems
    )
    with pytest.raises(ValueError):
        ai_reading.parse_reply('{"opening_balance":"abc","lines":[]}')


def test_alert_resolution_keep_and_move(
    actor: Any, member_actor: Any, hdfc: Any, make_account: Any, household: Any
) -> None:
    from pfm.ingestion.application import readers
    from pfm.ledger.infrastructure.models import JournalEntry

    other = make_account(nickname="SBI Savings", institution_code="SBI", last4="5678")
    imp = Import.objects.create(
        document_id=__import__("pfm.documents.application.services", fromlist=["x"])
        .store(b"%PDF-1.4 a", "a.pdf", AUDIT, source="email")
        .document.id,
        kind="alert",
        account_id=uuid.UUID(hdfc["id"]),
        state="posted",
    )
    from pfm.accounts.application import ingestion_support as support
    from pfm.ledger.application import ingestion_port

    acct = support.get(uuid.UUID(hdfc["id"]))

    def raise_alert(n: str) -> ExtractedLine:
        posted = ingestion_port.post_lines(
            actor,
            AUDIT,
            acct.ledger_account_id,
            "INR",
            [ingestion_port.LineToPost(n, dt.date(2026, 10, 3), "alert", Decimal("9.00"), "debit")],
            document_id=imp.document_id,
            import_id=imp.id,
            status="Inferred",
            origin="alert",
        )
        return ExtractedLine.objects.create(
            import_obj=imp,
            ordinal=int(n) * 10,
            line_date=dt.date(2026, 10, 3),
            narration="alert",
            description="alert",
            amount=Decimal("9.00"),
            direction="debit",
            entry_id=posted[n],
            alert_state="discrepancy",
        )

    with pytest.raises(Problem):
        alerts.resolve_discrepancy(uuid.uuid4(), "keep", member_actor, AUDIT)
    keep = raise_alert("1")
    assert alerts.resolve_discrepancy(keep.id, "keep", actor, AUDIT).alert_state == "confirmed"
    move = raise_alert("2")
    with pytest.raises(Problem):
        alerts.resolve_discrepancy(move.id, "move", actor, AUDIT)
    moved = alerts.resolve_discrepancy(
        move.id, "move", actor, AUDIT, move_to_account=uuid.UUID(other["id"])
    )
    assert moved.alert_state == "dismissed"
    assert JournalEntry.objects.filter(kind="reversal").count() >= 1
    bad = raise_alert("3")
    with pytest.raises(Problem):
        alerts.resolve_discrepancy(bad.id, "nonsense", actor, AUDIT)
    del readers


def test_review_items_helpers(submit: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp  # no account: account_needed
    assert reviews.open_reasons(imp) == ["account_needed"]
    again = reviews.open_item(imp, "account_needed", {"changed": True}, AUDIT)
    assert again.detail == {"changed": True}
    assert not reviews.resolve_item(imp, "gate_failed", AUDIT)
    assert not reviews.owner_resolved(imp, "account_needed")
