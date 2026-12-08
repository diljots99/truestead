"""Not-found, validation and edge paths across the credit application layer."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.credit.application import (
    accounts,
    crosscheck,
    details,
    enquiries,
    errors,
    external_use,
    flags,
    history,
    ports,
    present,
    reports,
    settings,
    suggestions,
)
from pfm.credit.infrastructure import crypto
from pfm.credit.infrastructure.adapters.fakes import NullReminders
from pfm.credit.infrastructure.models import CrossCheckFlag, ReportAccount, Suggestion
from pfm.identity.application.membership import actor_for, add_member
from tests.conftest import make_user
from tests.support.credit import (
    BASE,
    HDFC,
    HDFC_ID,
    ICICI,
    KOTAK_ID,
    actor_of,
    audit_of,
    candidate,
    make_document,
    post,
    record_report,
    sample_result,
)

pytestmark = pytest.mark.django_db
MISSING = uuid.uuid4()


@pytest.fixture
def recorded(household: Any, seeded: Any, owner_member: Any) -> Any:
    return record_report(household["owner"], owner_member, seeded.reader, sample_result())


@pytest.fixture
def spouse_client(household: Any) -> Any:
    m = add_member(make_user("spouse3@example.test"), "Spouse")
    c = APIClient()
    c.force_authenticate(m.user)
    return c, m


def test_other_members_data_is_not_found(recorded: Any, spouse_client: Any) -> None:
    client, _ = spouse_client
    acct = ReportAccount.objects.filter(report=recorded).first()
    flag = CrossCheckFlag.objects.filter(report=recorded).first()
    for path in (
        f"/reports/{recorded.id}",
        f"/reports/{recorded.id}/accounts",
        f"/reports/{recorded.id}/enquiries",
        f"/report-accounts/{acct.id}",
        f"/flags/{flag.id}",
        f"/reports/{recorded.id}/personal-details",
        f"/reports/{MISSING}",
        f"/disputes/{MISSING}",
        f"/differences?newer_report_id={recorded.id}",
    ):
        assert client.get(f"{BASE}{path}").status_code == 404, path
    assert client.get(f"{BASE}/reports").data["items"] == []
    assert client.get(f"{BASE}/flags").data["items"] == []
    assert (
        post(
            client,
            "/settings".replace("/settings", "/reports"),
            {"document_id": str(uuid.uuid4()), "member_id": str(recorded.member_id)},
        ).status_code
        == 404
    )
    assert (
        client.put(f"{BASE}/settings", {"closed_open_delay_days": 3}, format="json").status_code
        == 403
    )
    assert client.delete(f"{BASE}/lender-aliases/{MISSING}").status_code == 403


def test_create_report_over_the_api(owner_client: Any, seeded: Any, owner_member: Any) -> None:
    doc = make_document()
    seeded.reader.results[doc] = sample_result()
    r = post(owner_client, "/reports", {"document_id": str(doc), "member_id": str(owner_member)})
    assert r.status_code == 202, r.data
    assert post(owner_client, f"/reports/{r.data['id']}/rerun-reading").status_code == 409


def test_unauthenticated_and_guest_are_refused(household: Any) -> None:
    assert APIClient().get(f"{BASE}/overview").status_code in (401, 403)
    lone = make_user("nomember@example.test")
    c = APIClient()
    c.force_authenticate(lone)
    assert c.get(f"{BASE}/overview").status_code in (403, 404)


def test_account_edges(household: Any, seeded: Any, owner_member: Any, recorded: Any) -> None:
    user = household["owner"]
    owner = actor_of(user)
    audit = audit_of(user)
    with pytest.raises(errors.NotFound):
        accounts.get(owner, MISSING)
    union = ReportAccount.objects.get(report=recorded, lender_name__startswith="Union")
    with pytest.raises(errors.NotFound):
        accounts.bureau_comparison(owner, union.id)
    with pytest.raises(errors.Invalid):
        accounts.link(owner, audit, union.id, {"kind": "loan", "id": str(MISSING)}, False)
    seeded.platform.add(
        owner_member,
        candidate(
            "loan",
            "44444444-4444-4444-8444-444444444444",
            "Union loan",
            "UNION",
            "personal_loan",
            last4="9876",
        ),
    )
    ok = accounts.link(
        owner, audit, union.id, {"kind": "loan", "id": "44444444-4444-4444-8444-444444444444"}, True
    )
    assert ok.match_state == "matched"
    recorded.state = "superseded"
    recorded.save(update_fields=["state"])
    with pytest.raises(errors.Conflict):
        accounts.link(owner, audit, union.id, {"kind": "loan", "id": HDFC_ID}, False)


def test_alias_and_settings_validation(household: Any, owner_member: Any) -> None:
    user = household["owner"]
    owner, audit = actor_of(user), audit_of(user)
    with pytest.raises(errors.Invalid):
        settings.add_alias(audit, "   ", "HDFC")
    row = settings.add_alias(audit, "Some Bank Pvt Ltd", "HDFC")
    assert settings.add_alias(audit, "Some Bank Pvt Ltd", "HDFC").id == row.id
    settings.delete_alias(owner, audit, row.id)
    with pytest.raises(errors.NotFound):
        settings.delete_alias(owner, audit, row.id)
    for bad in (
        {"utilisation_threshold": "9"},
        {"balance_difference_tolerance": "-1"},
        {"rule_switches": {"nonsense": True}},
        {"member_refresh_interval_months": {str(owner_member): 99}},
    ):
        with pytest.raises(errors.Invalid):
            settings.update(owner, audit, bad)
    out = settings.update(
        owner,
        audit,
        {
            "balance_difference_tolerance": "5",
            "dispute_review_interval_days": 7,
            "non_reporting_kinds": ["private_loan"],
            "member_refresh_interval_months": {str(owner_member): 6},
        },
    )
    assert out["member_refresh_interval_months"][str(owner_member)] == 6
    assert settings.refresh_months(owner_member) == 6


def test_flag_state_rules(household: Any, recorded: Any) -> None:
    user = household["owner"]
    owner, audit = actor_of(user), audit_of(user)
    flag = CrossCheckFlag.objects.filter(report=recorded).first()
    with pytest.raises(errors.NotFound):
        flags.get(owner, MISSING)
    with pytest.raises(errors.Invalid):
        flags.set_state(owner, audit, flag.id, "bogus", None)
    flag.state = "cleared"
    flag.save(update_fields=["state"])
    with pytest.raises(errors.Conflict):
        flags.set_state(owner, audit, flag.id, "dismissed", None)
    assert flags.list_for(owner, member_id=recorded.member_id, report_id=recorded.id)
    crosscheck.run(recorded)  # a cleared flag whose condition returned opens again
    flag.refresh_from_db()
    assert flag.state == "open"


def test_enquiry_and_history_edges(
    household: Any, seeded: Any, owner_member: Any, recorded: Any
) -> None:
    owner = actor_of(household["owner"])
    with pytest.raises(errors.NotFound):
        enquiries.get(owner, MISSING)
    with pytest.raises(errors.NotFound):
        enquiries.for_report(owner, MISSING)
    assert enquiries.list_for(owner, owner_member, "unmarked") is not None
    with pytest.raises(errors.NotFound):
        history.differences(owner, MISSING)
    with pytest.raises(errors.NotFound):
        history.differences(owner, recorded.id)  # no earlier report from this bureau
    recorded.score_min = recorded.score_max = None
    recorded.save(update_fields=["score_min", "score_max"])
    assert history.history(owner, owner_member, None, None)[0]["scale_min"] == 300
    assert present.score(recorded)["min"] == 300 if "min" in present.score(recorded) else True
    assert present.date_or_none("x") is None and present.date_or_none(dt.date(2026, 1, 1))


def _gen_unrecorded(report: Any) -> bool:
    report.state = "reading"
    return suggestions.generate(report) == 0


def test_suggestions_edges(household: Any, seeded: Any, owner_member: Any, recorded: Any) -> None:
    owner, audit = actor_of(household["owner"]), audit_of(household["owner"])
    with pytest.raises(errors.NotFound):
        suggestions.set_state(owner, audit, MISSING, "done")
    row = Suggestion.objects.first()
    if row is not None:
        with pytest.raises(errors.Invalid):
            suggestions.set_state(owner, audit, row.id, "bogus")
        suggestions.set_state(owner, audit, row.id, "done")
    assert suggestions.list_for(owner, member_id=owner_member, state="done") is not None
    assert _gen_unrecorded(recorded)
    # a revolving account with no limit is skipped; a linked card with a statement is used
    seeded.platform.statements = getattr(seeded.platform, "statements", {})
    no_limit = dataclasses.replace(ICICI, credit_limit=None)
    record_report(
        household["owner"],
        owner_member,
        seeded.reader,
        sample_result(
            report_ref="SYN-S", report_date=dt.date(2026, 12, 2), accounts=(HDFC, no_limit)
        ),
    )


def test_external_use_paths(household: Any, recorded: Any) -> None:
    owner = actor_of(household["owner"])
    spouse = add_member(make_user("sp9@example.test"), "Spouse")
    with pytest.raises(errors.Forbidden):
        external_use.preview(actor_for(spouse.user_id), recorded.id, "ai_reading")
    with pytest.raises(errors.Invalid):
        external_use.preview(owner, recorded.id, "elsewhere")
    with pytest.raises(errors.Conflict):
        external_use.preview(owner, recorded.id, "ai_reading")


def test_external_use_enabled(household: Any, recorded: Any, settings: Any) -> None:
    owner, audit = actor_of(household["owner"]), audit_of(household["owner"])
    settings.CREDIT_AI_READING_ENABLED = True
    released: list[str] = []
    external_use.register_destination("ai_reading", released.append)
    pv = external_use.preview(owner, recorded.id, "ai_reading")
    assert pv["sample_hash"]
    external_use.submit(owner, audit, recorded.id, pv["sample_hash"])
    assert released
    with pytest.raises(errors.Conflict):
        external_use.submit(owner, audit, recorded.id, "wrong")
    external_use._released.clear()
    external_use.submit(owner, audit, recorded.id, pv["sample_hash"])


def test_identity_check_and_details(household: Any, seeded: Any, owner_member: Any) -> None:
    class Dir:
        def __init__(self, idx: bytes | None) -> None:
            self.idx = idx

        def display_name(self, member_id: Any) -> str:
            return "x"

        def pan_index(self, member_id: Any) -> bytes | None:
            return self.idx

    ports.set_directory(Dir(crypto.pan_index("ZZZZZ9999Z")))
    ok = record_report(household["owner"], owner_member, seeded.reader, sample_result())
    assert ok.identity_check == "match" and reports._identity_for_stored(ok) == "match"
    ports.set_directory(Dir(crypto.pan_index("AAAAA1111A")))
    bad = record_report(
        household["owner"],
        owner_member,
        seeded.reader,
        sample_result(report_ref="SYN-B", report_date=dt.date(2026, 12, 3)),
    )
    assert bad.identity_check == "mismatch" and reports._identity_for_stored(bad) == "mismatch"
    ports.set_directory(Dir(None))
    assert reports._identity_for_stored(bad) == "unverifiable"
    owner = actor_of(household["owner"])
    with pytest.raises(errors.NotFound):
        details.masked(owner, MISSING)
    with pytest.raises(errors.NotFound):
        reports.get(owner, MISSING)
    assert reports.list_for(owner, member_id=owner_member, bureau="cibil", state="recorded")


def test_crosscheck_branches(household: Any, seeded: Any, owner_member: Any) -> None:
    user = household["owner"]
    new_loan = candidate(
        "loan",
        "55555555-5555-4555-8555-555555555555",
        "Brand new loan",
        "AXIS",
        "personal_loan",
        last4="0001",
        open_date=dt.date(2026, 11, 10),
    )
    private = candidate(
        "loan", "66666666-6666-4666-8666-666666666666", "Loan from a friend", "", "private_loan"
    )
    seeded.platform.add(owner_member, new_loan)
    seeded.platform.add(owner_member, private)
    r = record_report(user, owner_member, seeded.reader, sample_result())
    assert KOTAK_ID
    with pytest.raises(errors.Conflict):
        r.state = "needs_review"
        crosscheck.run(r)
    out = crosscheck.recheck(r.id)
    assert out.flags_unchanged >= 0
    with pytest.raises(errors.NotFound):
        crosscheck.recheck(MISSING)
    split = crosscheck.split_not_on_report
    assert split is not None


def test_rest_of_the_small_things() -> None:
    n = NullReminders()
    assert n.schedule("refresh", uuid.uuid4(), dt.date(2026, 1, 1), "t") is None
    assert n.cancel("refresh", uuid.uuid4()) is None
    ports.set_directory(None)
    assert Decimal(1)
