"""Create, read, check, record, duplicate, review, reassign (T023, T029, T033)."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from pfm.credit.application import errors, reports
from pfm.credit.domain.schema import ReadFailure, ReadSummary
from pfm.credit.infrastructure.models import (
    BureauReport,
    CrossCheckFlag,
    ReportAccount,
    ReportEnquiry,
)
from tests.support.credit import (
    actor_of,
    audit_of,
    make_document,
    record_report,
    sample_result,
)

pytestmark = pytest.mark.django_db


def test_report_is_read_checked_and_recorded(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    r = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    assert r.state == "recorded" and r.score == 742 and r.bureau == "cibil"
    assert r.check_result["passed"] is True
    assert ReportAccount.objects.filter(report=r).count() == 3
    assert ReportEnquiry.objects.filter(report=r).count() == 2
    assert r.cross_check_done and r.unknown_account_count == 1
    assert r.identity_check == "unverifiable"
    assert seeded.reminders.scheduled  # refresh reminder set


def test_failed_check_records_nothing(household: Any, seeded: Any, owner_member: Any) -> None:
    bad = dataclasses.replace(sample_result(), summary=ReadSummary(account_count=4))
    r = record_report(household["owner"], owner_member, seeded.reader, bad)
    assert r.state == "needs_review" and r.check_result["passed"] is False
    assert ReportAccount.objects.filter(report=r).count() == 0
    assert ReportEnquiry.objects.filter(report=r).count() == 0
    assert CrossCheckFlag.objects.filter(report=r).count() == 0


def test_unreadable_layout_goes_to_review_and_can_be_read_again(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    doc = make_document()
    seeded.reader.results[doc] = ReadFailure("Unknown layout")
    r = reports.create(
        actor_of(household["owner"]), audit_of(household["owner"]), doc, owner_member, None
    )
    r = reports.process(r.id)
    assert r.state == "needs_review"
    seeded.reader.results[doc] = sample_result()
    reports.rerun(actor_of(household["owner"]), audit_of(household["owner"]), r.id)
    assert reports.process(r.id).state == "recorded"
    with pytest.raises(errors.Conflict):
        reports.rerun(actor_of(household["owner"]), audit_of(household["owner"]), r.id)


def test_process_ignores_a_report_not_reading(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    r = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    assert reports.process(r.id).state == "recorded"


def test_same_report_number_is_a_duplicate(household: Any, seeded: Any, owner_member: Any) -> None:
    first = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    second = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    assert second.state == "duplicate" and second.duplicate_of_id == first.id


def test_create_rules(household: Any, seeded: Any, owner_member: Any) -> None:
    user = household["owner"]
    with pytest.raises(errors.NotFound):
        reports.create(actor_of(user), audit_of(user), owner_member, owner_member, None)
    doc = make_document()
    with pytest.raises(errors.Invalid):
        reports.create(actor_of(user), audit_of(user), doc, owner_member, "nobureau")
    reports.create(actor_of(user), audit_of(user), doc, owner_member, "cibil")
    with pytest.raises(errors.Conflict):
        reports.create(actor_of(user), audit_of(user), doc, owner_member, None)


def test_email_intake_records_the_source(household: Any, seeded: Any, owner_member: Any) -> None:
    doc = make_document()
    r = reports.create_from_collected(doc, owner_member, "experian")
    assert r.source == "email"


def test_enquiry_marks_carry_to_later_reports(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    from pfm.credit.application import enquiries

    user = household["owner"]
    first = record_report(user, owner_member, seeded.reader, sample_result())
    enquiry = ReportEnquiry.objects.filter(report=first, lender_name__startswith="Unknown").get()
    enquiries.mark(actor_of(user), audit_of(user), enquiry.id, "not_recognised")
    assert CrossCheckFlag.objects.filter(report=first, kind="unrecognised_enquiry").count() == 1
    later = record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(report_date=first.report_date.replace(day=25), report_ref="SYN-2"),
    )
    assert (
        ReportEnquiry.objects.get(report=later, lender_name__startswith="Unknown").recognised
        == "not_recognised"
    )
    assert CrossCheckFlag.objects.filter(report=later, kind="unrecognised_enquiry").count() == 1
    with pytest.raises(errors.Invalid):
        enquiries.mark(actor_of(user), audit_of(user), enquiry.id, "maybe")


def test_reassign_supersede_purge_and_source_deleted(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    from pfm.identity.application.membership import add_member
    from tests.conftest import make_user

    user = household["owner"]
    spouse = add_member(make_user("spouse@example.test"), "Spouse").person_id
    r = record_report(user, owner_member, seeded.reader, sample_result())
    moved = reports.reassign(actor_of(user), audit_of(user), r.id, spouse)
    assert moved.member_id == spouse
    assert CrossCheckFlag.objects.filter(report=r, member_id=spouse).exists()
    with pytest.raises(errors.NotFound):
        reports.reassign(actor_of(user), audit_of(user), r.id, owner_member.__class__(int=1))
    assert reports.deletion_impact(actor_of(user), r.id)["accounts"] == 3
    assert reports.mark_source_deleted(r.document_id) == 1
    r.refresh_from_db()
    assert r.state == "superseded" and r.superseded_reason == "source_deleted"
    with pytest.raises(errors.Conflict):
        reports.supersede(actor_of(user), audit_of(user), r.id)
    with pytest.raises(errors.Conflict):
        reports.reassign(actor_of(user), audit_of(user), r.id, spouse)
    r2 = record_report(user, owner_member, seeded.reader, sample_result(report_ref="SYN-9"))
    reports.supersede(actor_of(user), audit_of(user), r2.id)
    r3 = record_report(user, owner_member, seeded.reader, sample_result(report_ref="SYN-10"))
    reports.purge(actor_of(user), audit_of(user), r3.id)
    assert not BureauReport.objects.filter(id=r3.id).exists()


def test_reading_check_totals_are_exact(household: Any, seeded: Any, owner_member: Any) -> None:
    base = sample_result()
    s = base.summary
    off = dataclasses.replace(
        base, summary=dataclasses.replace(s, total_balance=s.total_balance + Decimal("0.01"))
    )
    assert (
        record_report(household["owner"], owner_member, seeded.reader, off).state == "needs_review"
    )
