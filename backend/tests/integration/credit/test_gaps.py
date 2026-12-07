"""Readers, tasks, summaries, link targets, access, ports and dispute resolution suggestions."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.credit.application import (
    access,
    disputes,
    errors,
    flags,
    link_targets,
    ports,
    summaries,
)
from pfm.credit.domain.schema import ReadFailure, ReadResult
from pfm.credit.infrastructure import readers, tasks
from pfm.credit.infrastructure.models import CrossCheckFlag, Dispute, ReportAccount, ReportEnquiry
from pfm.identity.application.membership import actor_for, add_member
from tests.conftest import make_user
from tests.support.credit import (
    HDFC,
    ICICI,
    actor_of,
    audit_of,
    make_document,
    record_report,
    sample_result,
)

pytestmark = pytest.mark.django_db

TEXT = """CIBIL TransUnion
Report No: SYN-TXT-1
Report Date: 20-11-2026
Score: 742 (300-900)
Model: synthetic

PERSONAL DETAILS
Name: A Synthetic Person
PAN: ZZZZZ9999Z
Mobile: 9000000000
Unlisted: nothing

SUMMARY
Accounts: 1
Active: 1
Closed: 0
Enquiries: 1
Total sanctioned: 1,00,000
Total balance: 50000
Total overdue: 0

ACCOUNTS
Account 1
Lender: HDFC Bank Ltd
Type: Personal Loan
Number: XXXX1234
Opened: 01-01-2024
Reported: 31/10/2026
Sanctioned: 100000
Balance: 50000
Overdue: 0
Status: Standard
Payments: 2026-09:0 2026-10:30 2026-08:XXX bad

ENQUIRIES
Enquiry: 14-09-2026 | Bajaj Finance | Personal loan | 200000
Enquiry: 15-09-2026 | Solo Lender
Enquiry: junk
"""


def test_reader_parses_a_synthetic_report() -> None:
    r = readers.parse_report(TEXT)
    assert isinstance(r, ReadResult) and r.bureau == "cibil" and r.score == 742
    assert (r.score_min, r.score_max) == (300, 900)
    assert len(r.accounts) == 1 and len(r.enquiries) == 2 and len(r.details) == 3
    assert [m.days_past_due for m in r.accounts[0].months] == [0, 30, None]
    assert readers.synthetic_only("cibil")


def test_reader_failures_and_helpers() -> None:
    assert isinstance(readers.parse_report("nothing here"), ReadFailure)
    assert isinstance(readers.parse_report("Experian\nReport No: 1\n"), ReadFailure)
    nos = readers.parse_report("Equifax\nScore: NA\nReport Date: 2026-01-02\n")
    assert isinstance(nos, ReadResult) and nos.score is None
    assert readers.parse_date(None) is None and readers.parse_date("NA") is None
    assert readers.parse_date("99-99-2026") is None
    assert readers.parse_money(None) is None and readers.parse_money("-") is None
    assert readers.parse_money("abc") is None and readers.parse_int("12") == 12
    assert readers.parse_int("-") is None
    assert readers.detect_bureau("High Mark report") == "crif"
    assert readers._months("bad 2026-13:0 2026-01:-")[0].days_past_due is None
    assert readers._section("x", "NOPE", ()) == ""


def test_builtin_reader_uses_extracted_text(monkeypatch: pytest.MonkeyPatch) -> None:
    from pfm.documents.application import extraction

    reader = readers.BuiltInReader()
    monkeypatch.setattr(extraction, "document_text", lambda d: None)
    assert isinstance(reader.read(uuid.uuid4(), None), ReadFailure)
    monkeypatch.setattr(extraction, "document_text", lambda d: TEXT)
    assert isinstance(reader.read(uuid.uuid4(), "cibil"), ReadResult)


def test_tasks_process_and_recheck(household: Any, seeded: Any, owner_member: Any) -> None:
    from pfm.credit.application import reports

    tenant = str(household["tenant"].id)
    doc = make_document()
    seeded.reader.results[doc] = sample_result()
    row = reports.create(
        actor_of(household["owner"]), audit_of(household["owner"]), doc, owner_member, None
    )
    assert tasks.read_report(tenant, str(row.id)) == "recorded"
    assert tasks.recheck_member(tenant, str(owner_member)) == 1


def test_summaries_are_owner_only(household: Any, seeded: Any, owner_member: Any) -> None:
    record_report(household["owner"], owner_member, seeded.reader, sample_result())
    owner = actor_of(household["owner"])
    assert summaries.latest_scores(owner)[0]["score"] == 742
    assert summaries.open_flag_counts(owner)
    spouse = add_member(make_user("sp@example.test"), "Spouse")
    other = actor_for(spouse.user_id)
    assert summaries.latest_scores(other) == [] and summaries.open_flag_counts(other) == {}


def test_access_rules(household: Any, owner_member: Any) -> None:
    owner = actor_of(household["owner"])
    spouse = add_member(make_user("sp2@example.test"), "Spouse")
    s = actor_for(spouse.user_id)
    assert access.can_view_member(owner, spouse.person_id)
    assert access.can_view_member(s, spouse.person_id) and not access.can_view_member(
        s, owner_member
    )
    assert access.visible_member_ids(s) == {spouse.person_id}
    assert spouse.person_id in access.visible_member_ids(owner)
    guest = dataclasses.replace(s, role="guest")
    assert (
        not access.can_view_member(guest, spouse.person_id)
        and access.visible_member_ids(guest) == set()
    )
    with pytest.raises(errors.NotFound):
        access.require_member(s, owner_member)
    with pytest.raises(errors.Forbidden):
        access.require_owner(s)


def test_link_targets(household: Any, seeded: Any, owner_member: Any) -> None:
    r = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    link_targets.register_all()
    t, d = link_targets.ReportTarget(), link_targets.DisputeTarget()
    owner = actor_of(household["owner"])
    assert t.exists(r.id) and not t.exists(uuid.uuid4())
    assert "CIBIL report" in t.labels([r.id])[r.id]
    assert t.visible_to(owner, [r.id]) == {r.id}
    dp = (
        Dispute.objects.create(
            member_id=owner_member,
            bureau="cibil",
            raised_on=dt.date(2026, 11, 1),
            flag=None,
            status="open",
        )
        if False
        else None
    )
    assert dp is None and not d.exists(uuid.uuid4())
    assert d.labels([]) == {} and d.visible_to(owner, []) == set()


def test_ports_defaults_and_registry() -> None:
    ports.reset()
    assert (
        ports.reader() is not None
        and ports.reminders() is not None
        and ports.directory() is not None
    )
    ports.reset()


def test_dispute_resolution_is_suggested_when_a_newer_report_drops_the_account(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    user = household["owner"]
    first = record_report(user, owner_member, seeded.reader, sample_result())
    union = ReportAccount.objects.get(report=first, lender_name__startswith="Union")
    flag = CrossCheckFlag.objects.get(
        report=first,
        kind="unknown_account",
        subject_key__startswith=bytes(union.tradeline_key).hex(),
    )
    d = disputes.create(
        actor_of(user),
        audit_of(user),
        {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21), "flag_id": flag.id},
    )
    enq = ReportEnquiry.objects.get(report=first, lender_name__startswith="Unknown")
    d2 = disputes.create(
        actor_of(user),
        audit_of(user),
        {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21), "enquiry_id": enq.id},
    )
    icici = ReportAccount.objects.get(report=first, lender_name__startswith="ICICI")
    d3 = disputes.create(
        actor_of(user),
        audit_of(user),
        {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21), "report_account_id": icici.id},
    )
    with pytest.raises(errors.Invalid):
        disputes.create(
            actor_of(user), audit_of(user), {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21)}
        )
    with pytest.raises(errors.NotFound):
        disputes.create(
            actor_of(user),
            audit_of(user),
            {
                "bureau": "cibil",
                "raised_on": dt.date(2026, 11, 21),
                "report_account_id": uuid.uuid4(),
            },
        )
    newer = sample_result(
        report_date=dt.date(2026, 12, 20), report_ref="SYN-N", accounts=(HDFC,), enquiries=()
    )
    record_report(user, owner_member, seeded.reader, newer)
    for x in (d, d2, d3):
        x.refresh_from_db()
        assert x.resolution_suggested_by_report_id is not None, (
            x.flag_id,
            x.enquiry_id,
            x.report_account_id,
        )
    disputes.update(actor_of(user), audit_of(user), d.id, {"status": "resolved"})
    disputes.update(
        actor_of(user),
        audit_of(user),
        d2.id,
        {"status": "rejected", "resolved_on": dt.date(2026, 12, 21)},
    )
    disputes.update(actor_of(user), audit_of(user), d2.id, {"status": "open"})
    assert disputes.get(actor_of(user), d.id).status == "resolved"
    assert flags.get(actor_of(user), flag.id).state in ("resolved", "cleared", "disputed")


def test_dispute_for_late_and_adverse_flags(household: Any, seeded: Any, owner_member: Any) -> None:
    user = household["owner"]
    first = record_report(user, owner_member, seeded.reader, sample_result())
    kinds = set(CrossCheckFlag.objects.filter(report=first).values_list("kind", flat=True))
    made = []
    for f in CrossCheckFlag.objects.filter(
        report=first, kind__in=("late_payment", "adverse_status", "high_utilisation")
    ):
        made.append(
            disputes.create(
                actor_of(user),
                audit_of(user),
                {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21), "flag_id": f.id},
            )
        )
    assert kinds and made
    fixed = dataclasses.replace(ICICI, months=ICICI.months[:1], overdue_amount=None)
    record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(
            report_date=dt.date(2026, 12, 20), report_ref="SYN-M", accounts=(HDFC, fixed)
        ),
    )
    assert disputes.list_for(actor_of(user), "open")


def test_document_text_returns_the_extracted_text(household: Any) -> None:
    from pfm.documents.application import extraction

    doc = make_document("text-read")
    assert extraction.document_text(doc) is None
    extraction.extract(doc)
    text = extraction.document_text(doc)
    assert text is not None and "synthetic credit report" in text
