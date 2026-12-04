"""Settings endpoints: read, save with If-Match, validation, reset, versions, audit (US3)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord

pytestmark = pytest.mark.django_db
URL = "/api/v1/health-score/settings"


def put(client: Any, body: dict[str, Any], match: str | None = "1", key: str | None = None) -> Any:
    headers = {"HTTP_IDEMPOTENCY_KEY": key or str(uuid.uuid4())}
    if match is not None:
        headers["HTTP_IF_MATCH"] = match
    return client.put(URL, body, format="json", **headers)


WEIGHTS = {
    "savings": "20",
    "debt": "25",
    "liquidity": "35",
    "investments": "20",
    "credit_utilisation": "0",
    "insurance_cover": "0",
    "credit_score": "0",
    "goal_progress": "0",
}


def test_first_read_creates_version_one_from_defaults(owner_client: Any) -> None:
    body = owner_client.get(URL).json()
    assert body["version_no"] == 1 and body["origin"] == "defaults"
    assert body["weights"]["savings"] == "25" and body["weights"]["credit_score"] == "0"
    liquidity = next(b for b in body["bands"] if b["component_key"] == "liquidity")
    assert liquidity["points"][-1] == {"threshold": "6", "score": "100"}


def test_save_new_weights_recomputes_from_the_same_inputs(owner_client: Any, facts: Any) -> None:
    facts()
    before = owner_client.get("/api/v1/health-score").json()
    assert before["score_display"] == 83
    r = put(owner_client, {"weights": WEIGHTS, "note": "more on cash"})
    assert r.status_code == 200 and r.json()["version_no"] == 2 and r.json()["origin"] == "edited"
    after = owner_client.get("/api/v1/health-score").json()
    assert (
        after["settings"]["version_no"] == 2 and after["settings"]["weights"]["liquidity"] == "35"
    )
    assert after["score_display"] == 80  # 17.5 + 20.4 + 22.2 + 20
    assert after["score_display"] != before["score_display"]


def test_weights_must_total_100_with_the_difference(owner_client: Any) -> None:
    r = put(owner_client, {"weights": {**WEIGHTS, "liquidity": "34"}})
    assert r.status_code == 422 and r.json()["code"] == "weights_do_not_total_100"
    assert "1 under 100" in r.json()["detail"]
    assert owner_client.get(URL).json()["version_no"] == 1


def test_changed_band_is_used_and_reset_restores_defaults(owner_client: Any, facts: Any) -> None:
    facts()
    bands = [
        {
            "component_key": "liquidity",
            "points": [
                {"threshold": "0", "score": "0"},
                {"threshold": "3", "score": "30"},
                {"threshold": "9", "score": "100"},
            ],
        }
    ]
    r = put(owner_client, {"weights": WEIGHTS, "bands": bands})
    assert r.status_code == 200
    detail = owner_client.get("/api/v1/health-score/components/liquidity").json()
    assert detail["bands"][-1] == {"threshold": "9", "score": "100"}
    reset = owner_client.post(f"{URL}/reset", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert reset.status_code == 200 and reset.json()["origin"] == "reset_to_defaults"
    assert reset.json()["weights"]["savings"] == "25"
    again = owner_client.get("/api/v1/health-score/components/liquidity").json()
    assert again["bands"][-1] == {"threshold": "6", "score": "100"}
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"health.settings.saved", "health.settings.reset"} <= actions


@pytest.mark.parametrize(
    "bad",
    [
        {"weights": "no"},
        {"weights": {**WEIGHTS, "nonsense": "0"}},
        {"weights": {**WEIGHTS, "savings": "abc"}},
        {"weights": {**WEIGHTS, "savings": "NaN"}},
        {"weights": WEIGHTS, "bands": [{"component_key": "zzz", "points": []}]},
        {
            "weights": WEIGHTS,
            "bands": [{"component_key": "savings", "points": [{"threshold": "1", "score": "1"}]}],
        },
        {
            "weights": WEIGHTS,
            "bands": [
                {
                    "component_key": "debt",
                    "points": [{"threshold": "0", "score": "0"}, {"threshold": "1", "score": "50"}],
                }
            ],
        },
    ],
)
def test_invalid_settings_are_refused(owner_client: Any, bad: dict[str, Any]) -> None:
    assert put(owner_client, bad).status_code == 422


def test_if_match_is_required_and_checked(owner_client: Any) -> None:
    owner_client.get(URL)
    assert put(owner_client, {"weights": WEIGHTS}, match=None).status_code == 412
    assert put(owner_client, {"weights": WEIGHTS}, match="9").status_code == 412
    assert put(owner_client, {"weights": WEIGHTS}, match='"1"').status_code == 200


def test_same_idempotency_key_replays(owner_client: Any) -> None:
    key = str(uuid.uuid4())
    first = put(owner_client, {"weights": WEIGHTS}, key=key)
    second = put(owner_client, {"weights": WEIGHTS}, key=key)
    assert first.json() == second.json()
    assert owner_client.get(f"{URL}/versions").json()["items"][0]["version_no"] == 2


def test_members_read_but_cannot_write(member: Any) -> None:
    client, _ = member
    assert client.get(URL).status_code == 200
    assert put(client, {"weights": WEIGHTS}).status_code == 403
    assert client.post(f"{URL}/reset", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())).status_code == 403


def test_versions_are_listed_newest_first_with_a_cursor(owner_client: Any) -> None:
    for _ in range(21):
        assert (
            owner_client.post(f"{URL}/reset", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())).status_code
            == 200
        )
    page = owner_client.get(f"{URL}/versions").json()
    assert [v["version_no"] for v in page["items"]][:2] == [22, 21] and len(page["items"]) == 20
    rest = owner_client.get(f"{URL}/versions", {"cursor": page["next_cursor"]}).json()
    assert rest["next_cursor"] is None and rest["items"][-1]["version_no"] == 1
    assert owner_client.get(f"{URL}/versions", {"cursor": "x"}).status_code == 422


def test_optional_component_gets_a_weight(owner_client: Any, facts: Any) -> None:
    facts(utilisation={"used": "20", "limit": "100"})
    weights = {
        **WEIGHTS,
        "savings": "20",
        "debt": "20",
        "liquidity": "20",
        "investments": "20",
        "credit_utilisation": "20",
    }
    assert put(owner_client, {"weights": weights}).status_code == 200
    body = owner_client.get("/api/v1/health-score").json()
    util = next(c for c in body["components"] if c["key"] == "credit_utilisation")
    assert util["status"] == "known" and util["score"] == "85"
