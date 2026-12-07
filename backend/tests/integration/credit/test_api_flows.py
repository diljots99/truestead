"""API flows: accounts, flags, enquiries, disputes, suggestions, settings, history, reveal."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.credit.infrastructure.models import CrossCheckFlag, ReportAccount
from tests.support.credit import (
    HDFC_ID,
    ICICI_ID,
    get,
    patch,
    post,
    put,
    record_report,
    sample_result,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def recorded(household: Any, seeded: Any, owner_member: Any) -> Any:
    return record_report(household["owner"], owner_member, seeded.reader, sample_result())


def acct(report: Any, prefix: str) -> ReportAccount:
    return ReportAccount.objects.filter(report=report, lender_name__startswith=prefix).get()


def test_overview_lists_and_reads(owner_client: Any, recorded: Any) -> None:
    assert get(owner_client, "/overview").status_code == 200
    assert get(owner_client, "/reports").data["items"]
    assert get(owner_client, "/reports", bureau="cibil", state="recorded").status_code == 200
    detail = get(owner_client, f"/reports/{recorded.id}")
    assert detail.status_code == 200
    assert get(owner_client, f"/reports/{recorded.id}/enquiries").status_code == 200
    assert get(owner_client, "/enquiries", recognised="unmarked").status_code == 200
    assert get(owner_client, "/flags").data["items"]
    one = get(owner_client, "/flags").data["items"][0]["id"]
    assert get(owner_client, f"/flags/{one}").status_code == 200
    assert patch(owner_client, f"/flags/{one}", {"state": "acknowledged"}).status_code == 200
    assert patch(owner_client, f"/flags/{one}", {"state": "open"}).status_code == 200
    assert get(owner_client, "/flags", kind="unknown_account", state="open").status_code == 200


def test_accounts_link_not_mine_prefill_and_comparison(owner_client: Any, recorded: Any) -> None:
    r = get(owner_client, f"/reports/{recorded.id}/accounts")
    assert r.status_code == 200
    assert (
        get(owner_client, f"/reports/{recorded.id}/accounts", match_state="unknown").status_code
        == 200
    )
    hdfc, union = acct(recorded, "HDFC"), acct(recorded, "Union")
    assert get(owner_client, f"/report-accounts/{hdfc.id}").status_code == 200
    assert get(owner_client, f"/report-accounts/{hdfc.id}/bureau-comparison").status_code == 200
    cands = get(owner_client, f"/report-accounts/{union.id}/candidates")
    assert cands.status_code == 200
    link = post(
        owner_client,
        f"/report-accounts/{union.id}/link",
        {"record": {"kind": "loan", "id": HDFC_ID}, "remember_lender_alias": True},
    )
    assert link.status_code == 200, link.data
    assert get(owner_client, "/lender-aliases").status_code == 200
    alias = get(owner_client, "/lender-aliases").data
    if alias:
        from tests.support.credit import BASE

        assert owner_client.delete(f"{BASE}/lender-aliases/{alias[0]['id']}").status_code == 204
    assert get(owner_client, f"/report-accounts/{union.id}/prefill").status_code in (
        200,
        404,
        409,
        422,
    )
    icici = acct(recorded, "ICICI")
    nm = post(
        owner_client,
        f"/report-accounts/{icici.id}/not-mine",
        {"raised_on": "2026-11-21", "notes": "n"},
    )
    assert nm.status_code == 201, nm.data
    assert post(owner_client, f"/report-accounts/{hdfc.id}/expected-absent").status_code in (
        200,
        409,
        422,
    )
    assert post(owner_client, f"/reports/{recorded.id}/recheck").status_code == 200


def test_disputes_enquiries_and_suggestions(owner_client: Any, recorded: Any) -> None:
    from pfm.credit.infrastructure.models import ReportEnquiry

    enq = ReportEnquiry.objects.filter(report=recorded).first()
    m = put(owner_client, f"/enquiries/{enq.id}/mark", {"recognised": "not_recognised"})
    assert m.status_code == 200
    d = post(
        owner_client,
        "/disputes",
        {"bureau": "cibil", "raised_on": "2026-11-21", "enquiry_id": str(enq.id)},
    )
    assert d.status_code == 201, d.data
    did = d.data["id"]
    assert get(owner_client, "/disputes", status="open").status_code == 200
    assert get(owner_client, f"/disputes/{did}").status_code == 200
    assert (
        patch(owner_client, f"/disputes/{did}", {"mark_reviewed": True, "notes": "x"}).status_code
        == 200
    )
    assert (
        patch(
            owner_client, f"/disputes/{did}", {"status": "resolved", "resolved_on": "2026-12-01"}
        ).status_code
        == 200
    )
    assert patch(owner_client, f"/disputes/{did}", {"password": "x"}).status_code == 400
    s = get(owner_client, "/suggestions")
    assert s.status_code == 200
    for item in s.data["items"][:1]:
        assert (
            patch(owner_client, f"/suggestions/{item['id']}", {"state": "dismissed"}).status_code
            == 200
        )


def test_settings_history_differences(
    owner_client: Any, household: Any, seeded: Any, owner_member: Any
) -> None:
    assert get(owner_client, "/settings").status_code == 200
    up = put(
        owner_client,
        "/settings",
        {
            "utilisation_threshold": "0.5",
            "closed_open_delay_days": 10,
            "rule_switches": {"high_utilisation": False},
        },
    )
    assert up.status_code == 200, up.data
    assert put(owner_client, "/settings", {"utilisation_threshold": "abc"}).status_code in (
        400,
        422,
    )
    first = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    second = record_report(
        household["owner"],
        owner_member,
        seeded.reader,
        sample_result(report_date=dt.date(2026, 12, 5), report_ref="SYN-2", score=760),
    )
    h = get(owner_client, "/history")
    assert h.status_code == 200 and h.data["series"]
    assert (
        get(
            owner_client,
            "/history",
            member_id=str(owner_member),
            **{"from": "2026-01-01", "to": "2026-12-31"},
        ).status_code
        == 200
    )
    assert get(owner_client, "/differences").status_code == 422
    assert get(owner_client, "/differences", newer_report_id=str(second.id)).status_code == 200
    assert first.id != second.id


def test_reveal_needs_reauth_and_is_audited(
    owner_client: Any, recorded: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.audit.infrastructure.models import AuditRecord

    assert get(owner_client, f"/reports/{recorded.id}/personal-details").status_code == 200
    denied = post(
        owner_client, f"/reports/{recorded.id}/personal-details/reveal", {"kinds": ["pan"]}
    )
    assert denied.status_code in (401, 403)
    monkeypatch.setattr("pfm.credit.api.base.recently_authenticated", lambda r: True)
    ok = post(owner_client, f"/reports/{recorded.id}/personal-details/reveal", {"kinds": ["pan"]})
    assert ok.status_code == 200, ok.data
    assert "no-store" in ok["Cache-Control"]
    assert AuditRecord.objects.filter(object_type="credit_report").exists()


def test_external_use_is_disabled_by_default(
    owner_client: Any, recorded: Any, settings: Any
) -> None:
    r = post(
        owner_client, f"/reports/{recorded.id}/external-preview", {"destination": "ai_reading"}
    )
    assert r.status_code in (403, 404, 409, 422)
    settings.CREDIT_AI_READING_ENABLED = True
    pv = post(
        owner_client, f"/reports/{recorded.id}/external-preview", {"destination": "ai_reading"}
    )
    if pv.status_code == 200:
        sub = post(
            owner_client,
            f"/reports/{recorded.id}/external-submissions",
            {"sample_hash": pv.data.get("sample_hash", "x")},
        )
        assert sub.status_code in (202, 409, 422)


def test_reassign_rerun_over_api(owner_client: Any, recorded: Any, owner_member: Any) -> None:
    assert (
        post(
            owner_client, f"/reports/{recorded.id}/reassign", {"member_id": str(owner_member)}
        ).status_code
        == 200
    )
    assert post(owner_client, f"/reports/{recorded.id}/rerun-reading").status_code == 409
    assert CrossCheckFlag.objects.filter(report=recorded).exists()
    assert ICICI_ID
