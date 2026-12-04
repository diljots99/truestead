"""US4: month-end history, exact change explanations, reproducibility, changed facts."""

from __future__ import annotations

import itertools
import uuid
from typing import Any

import pytest

from pfm.health.application import month_end
from pfm.health.infrastructure import models as m
from pfm.health.infrastructure.tasks import month_end_snapshots, month_end_snapshots_for

pytestmark = pytest.mark.django_db
URL = "/api/v1/health-score"
WEIGHTS = {
    "savings": "10",
    "debt": "10",
    "liquidity": "70",
    "investments": "10",
    "credit_utilisation": "0",
    "insurance_cover": "0",
    "credit_score": "0",
    "goal_progress": "0",
}


def save_weights(client: Any, weights: dict[str, str], match: str) -> Any:
    return client.put(
        f"{URL}/settings",
        {"weights": weights},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        HTTP_IF_MATCH=match,
    )


def test_twelve_points_each_equal_a_fresh_computation(api: Any, facts: Any) -> None:
    facts("twelve-months")
    body = api("/history").json()
    assert body["settings_view"] == "at_time" and body["next_cursor"] is None
    assert len(body["items"]) == 12
    assert (
        body["items"][0]["month_end"] == "2025-12-31"
        and body["items"][-1]["month_end"] == "2026-11-30"
    )
    for point in body["items"]:
        fresh = api("", as_of=point["month_end"]).json()
        assert (
            point["score_display"] == fresh["score_display"] and point["status"] == fresh["status"]
        )
    assert m.Snapshot.objects.count() == 12


def test_every_explanation_sums_exactly_to_its_change(api: Any, facts: Any) -> None:
    facts("twelve-months")
    points = api("/history").json()["items"]
    for before, after in itertools.pairwise(points):
        e = api(f"/history/{after['month_end']}/explanation").json()
        assert e["change"] == after["score_display"] - before["score_display"]
        assert sum(part["delta"] for part in e["parts"]) == e["change"]
        assert e["previous_month_end"] == before["month_end"] and e["settings_changed"] is False
    e = api("/history/2026-11-30/explanation").json()
    liquidity = next(p for p in e["parts"] if p["component_key"] == "liquidity")
    assert liquidity["reason"].startswith("Money available now rose by ₹10,000.00")
    assert liquidity["input_changes"][0]["unit"] == "inr"


def test_explanation_without_a_score_says_so(api: Any, facts: Any) -> None:
    facts("three-unknown")
    e = api("/history/2026-11-30/explanation").json()
    assert e["change"] is None and e["parts"] == [] and e["note"]


def test_settings_views_at_time_and_current(owner_client: Any, api: Any, facts: Any) -> None:
    facts("twelve-months")
    at_time = api("/history").json()
    assert save_weights(owner_client, WEIGHTS, "1").status_code == 200
    unchanged = api("/history").json()
    # months before the save keep the settings in force at the time; the save day takes the new ones
    assert [p["score_display"] for p in unchanged["items"][:-1]] == [
        p["score_display"] for p in at_time["items"][:-1]
    ]
    assert unchanged["items"][-1]["settings_version_no"] == 2
    current = api("/history", settings_view="current").json()
    assert current["settings_view"] == "current"
    assert all(p["settings_version_no"] == 2 for p in current["items"])
    assert [p["score_display"] for p in current["items"]] != [
        p["score_display"] for p in at_time["items"]
    ]
    assert api("/history", settings_view="other").status_code == 422
    e = api("/history/2026-11-30/explanation", settings_view="current").json()
    assert e["settings_view"] == "current" and sum(p["delta"] for p in e["parts"]) == e["change"]


def test_a_new_settings_version_is_flagged_in_the_explanation(
    owner_client: Any, api: Any, facts: Any
) -> None:
    facts("twelve-months")
    api("/history")
    save_weights(owner_client, WEIGHTS, "1")
    e = api("/history/2026-11-30/explanation").json()
    assert e["settings_changed"] is True and e["settings_view"] == "at_time"
    assert sum(p["delta"] for p in e["parts"]) == e["change"]


def test_changed_facts_are_flagged_and_the_stored_snapshot_is_untouched(
    api: Any, facts: Any
) -> None:
    data = facts("twelve-months")
    first = api("/history/2026-08-31").json()
    assert first["matches_stored"] is True and first["facts_changed"] is False
    stored = m.Snapshot.objects.get(as_of="2026-08-31")
    before = (stored.id, stored.facts_hash, stored.score_display)
    data["at"]["2026-08-31"]["available"] = "10000"  # a back-dated posting changes the facts
    again = api("/history/2026-08-31").json()
    assert again["facts_changed"] is True and again["matches_stored"] is False
    assert again["score"]["facts_changed"] is True
    assert {
        "component_key": "liquidity",
        "input_key": "available_now",
        "label": "Money available now",
        "before": "300000",
        "after": "10000",
    } in again["changed_inputs"]
    assert again["score"]["score_display"] < first["score"]["score_display"]
    stored.refresh_from_db()
    assert (stored.id, stored.facts_hash, stored.score_display) == before
    assert m.Snapshot.objects.filter(as_of="2026-08-31").count() == 1
    shown = next(p for p in api("/history").json()["items"] if p["month_end"] == "2026-08-31")
    assert shown["score_display"] == first["score"]["score_display"]


def test_recompute_rejects_dates_that_are_not_past_month_ends(api: Any, facts: Any) -> None:
    facts()
    assert api("/history/2026-08-15").status_code == 404
    assert api("/history/2027-01-31").status_code == 404
    assert api("/history/garbage").status_code == 422
    assert api("/history/2026-08-15/explanation").status_code == 404


def test_history_paging_and_range(api: Any, facts: Any) -> None:
    facts("twelve-months")
    page = api("/history", **{"from": "2024-01-01", "to": "2026-11-30"}).json()
    assert len(page["items"]) == 24 and page["next_cursor"] == "2026-01-31"
    rest = api(
        "/history", cursor=page["next_cursor"], **{"from": "2024-01-01", "to": "2026-11-30"}
    ).json()
    assert rest["items"][0]["month_end"] == "2026-01-31" and rest["next_cursor"] is None
    assert api("/history", cursor="zzz").status_code == 422
    assert api("/history", **{"from": "bad"}).status_code == 422
    future = api("/history", to="2030-12-31").json()
    assert future["items"][-1]["month_end"] == "2026-11-30"


def test_history_ends_the_month_before_when_today_is_mid_month(
    api: Any, facts: Any, fixed_clock: Any
) -> None:
    import datetime as dt

    from pfm.common import clock

    clock.set_clock(clock.FixedClock(dt.datetime(2026, 11, 15, 6, 30, tzinfo=dt.UTC)))
    facts("twelve-months")
    assert api("/history").json()["items"][-1]["month_end"] == "2026-10-31"


def test_month_end_job_stores_household_and_each_member(
    household: Any, member: Any, facts: Any
) -> None:
    import datetime as dt

    facts()
    from pfm.identity.application.membership import current_tenant

    assert current_tenant() is not None
    count = month_end.snapshot_last_month_end(dt.date(2026, 12, 3))
    assert count >= 1 and m.Snapshot.objects.filter(as_of="2026-11-30").count() == count
    assert month_end.snapshot_last_month_end(dt.date(2026, 11, 30)) == count  # idempotent
    assert m.Snapshot.objects.filter(as_of="2026-11-30").count() == count
    assert month_end_snapshots_for(str(household["tenant"].id)) == count


def test_month_end_job_for_every_household(household: Any, facts: Any) -> None:
    facts()
    assert month_end_snapshots() >= 1


def test_job_with_no_owner_does_nothing(household: Any) -> None:
    import datetime as dt

    from pfm.identity.infrastructure.models import Membership

    Membership.objects.update(active=False)

    assert month_end.snapshot_last_month_end(dt.date(2026, 12, 3)) == 0
