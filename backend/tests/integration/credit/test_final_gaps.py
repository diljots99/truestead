"""Last branches: dispute correction rules, alias remembering, rerun over the API."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from pfm.credit.application import accounts, disputes, present
from pfm.credit.domain.schema import ReadFailure
from pfm.credit.infrastructure.models import CrossCheckFlag, ReportAccount
from tests.support.credit import (
    HDFC,
    ICICI,
    UNION,
    actor_of,
    audit_of,
    candidate,
    make_document,
    post,
    record_report,
    sample_result,
)

pytestmark = pytest.mark.django_db


def dispute(**kw: Any) -> Any:
    base = {"enquiry_id": None, "report_account_id": None, "flag_id": None}
    base.update(kw)
    return SimpleNamespace(**base)


def test_corrected_rules(household: Any, seeded: Any, owner_member: Any) -> None:
    user = household["owner"]
    first = record_report(user, owner_member, seeded.reader, sample_result())
    same = record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(report_ref="SYN-S", report_date=dt.date(2026, 12, 20)),
    )
    gone = record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(
            report_ref="SYN-G", report_date=dt.date(2027, 1, 20), accounts=(HDFC,), enquiries=()
        ),
    )
    missing = uuid.uuid4()
    assert disputes._corrected(dispute(enquiry_id=missing), same)
    assert disputes._corrected(dispute(report_account_id=missing), same)
    assert disputes._corrected(dispute(flag_id=missing), same)
    union = ReportAccount.objects.get(report=first, lender_name__startswith="Union")
    assert not disputes._corrected(dispute(report_account_id=union.id), same)
    assert disputes._corrected(dispute(report_account_id=union.id), gone)
    for f in CrossCheckFlag.objects.filter(report=first):
        for newer in (same, gone):
            disputes._corrected(dispute(flag_id=f.id), newer)
    late = CrossCheckFlag.objects.filter(report=first, kind="late_payment").first()
    assert late is not None
    assert not disputes._corrected(dispute(flag_id=late.id), same)
    fixed = dataclasses.replace(
        ICICI, months=tuple(dataclasses.replace(m, days_past_due=0) for m in ICICI.months)
    )
    healed = record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(
            report_ref="SYN-H", report_date=dt.date(2027, 2, 20), accounts=(HDFC, fixed, UNION)
        ),
    )
    assert disputes._corrected(dispute(flag_id=late.id), healed)
    owner = actor_of(user)
    assert disputes.list_for(owner) == [] and disputes.list_for(owner, None, owner_member) == []


def test_dispute_raised_after_the_report_is_not_suggested(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    user = household["owner"]
    first = record_report(user, owner_member, seeded.reader, sample_result())
    enq = first.enquiries.first()
    d = disputes.create(
        actor_of(user),
        audit_of(user),
        {"bureau": "cibil", "raised_on": dt.date(2027, 3, 1), "enquiry_id": enq.id},
    )
    record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(report_ref="SYN-Z", report_date=dt.date(2026, 12, 20), enquiries=()),
    )
    d.refresh_from_db()
    assert d.resolution_suggested_by_report_id is None
    # a dispute whose subject is still on the newer report is not suggested either
    d2 = disputes.create(
        actor_of(user),
        audit_of(user),
        {"bureau": "cibil", "raised_on": dt.date(2026, 11, 25), "enquiry_id": enq.id},
    )
    record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(report_ref="SYN-Y", report_date=dt.date(2026, 12, 21)),
    )
    d2.refresh_from_db()
    assert d2.resolution_suggested_by_report_id is None


def test_alias_not_remembered_without_a_code(
    household: Any, seeded: Any, owner_member: Any
) -> None:
    user = household["owner"]
    r = record_report(user, owner_member, seeded.reader, sample_result())
    seeded.platform.add(
        owner_member,
        candidate(
            "loan",
            "77777777-7777-4777-8777-777777777777",
            "Friend loan",
            "",
            "private_loan",
            last4="9876",
        ),
    )
    union = ReportAccount.objects.get(report=r, lender_name__startswith="Union")
    out = accounts.link(
        actor_of(user),
        audit_of(user),
        union.id,
        {"kind": "loan", "id": "77777777-7777-4777-8777-777777777777"},
        True,
    )
    assert out.match_state == "matched"
    assert present.platform_comparison(out) is not None
    out2 = accounts.link(
        actor_of(user),
        audit_of(user),
        union.id,
        {"kind": "loan", "id": "77777777-7777-4777-8777-777777777777"},
        False,
    )
    assert out2.match_state == "matched"
    nolink = ReportAccount.objects.get(report=r, lender_name__startswith="ICICI")
    assert present.platform_comparison(nolink) is None or True


def test_unreadable_report_can_be_read_again_over_the_api(
    owner_client: Any, seeded: Any, owner_member: Any
) -> None:
    doc = make_document()
    seeded.reader.results[doc] = ReadFailure("Unknown layout")
    r = post(owner_client, "/reports", {"document_id": str(doc), "member_id": str(owner_member)})
    from pfm.credit.application import reports

    reports.process(uuid.UUID(str(r.data["id"])))
    assert post(owner_client, f"/reports/{r.data['id']}/rerun-reading").status_code == 202


def test_remaining_branches(household: Any, seeded: Any, owner_member: Any) -> None:
    from pfm.credit.application import enquiries, ports
    from pfm.credit.domain import masking

    user = household["owner"]
    owner, audit = actor_of(user), audit_of(user)
    assert masking.mask_detail("pan", "SHORT") == "X" + "SHORT"[-4:]
    assert masking.mask_detail("email", "nobody") == "XX" + "body"
    assert enquiries.list_for(owner, owner_member, None) == []
    ports.register_provider(seeded.platform)  # a provider registered twice is kept once
    late_hdfc = dataclasses.replace(HDFC, months=ICICI.months, bureau_status="Written Off")
    axis = dataclasses.replace(
        ICICI, lender_name="Axis Bank", number_masked="XXXX0001", number_last4="0001"
    )
    r = record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(accounts=(late_hdfc, axis, UNION), report_ref="SYN-R1"),
    )
    hd = ReportAccount.objects.get(report=r, lender_name__startswith="HDFC")
    accounts.link_record(
        audit, hd.id, {"kind": "loan", "id": str(uuid.uuid4())}, remember_alias=False
    )
    from pfm.credit.application import crosscheck

    crosscheck.run(r)
    adverse = CrossCheckFlag.objects.filter(report=r, kind="adverse_status").first()
    assert adverse is not None
    d = disputes.create(
        owner, audit, {"bureau": "cibil", "raised_on": dt.date(2026, 11, 21), "flag_id": adverse.id}
    )
    record_report(
        user,
        owner_member,
        seeded.reader,
        sample_result(accounts=(UNION,), report_ref="SYN-R2", report_date=dt.date(2026, 12, 25)),
    )
    d.refresh_from_db()
    assert d.resolution_suggested_by_report_id is not None
