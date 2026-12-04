"""T019, T023, T045, T054: health responses match specs/013 contracts/openapi.yaml.

Each response is validated against its component schema from the contract, with the references
inside the file resolved; the F01 Money, Problem and FactStatus shapes come from their own tests.
"""

# ruff: noqa: F811

from __future__ import annotations

import copy
import uuid
from typing import Any

import jsonschema
import pytest
import yaml
from django.conf import settings

from tests.support.health import api, facts  # noqa: F401

pytestmark = pytest.mark.django_db

SPEC = yaml.safe_load(
    (
        settings.BASE_DIR.parent / "specs/013-financial-health-score/contracts/openapi.yaml"
    ).read_text(encoding="utf-8")
)
STATUS = {"type": "string", "enum": ["Verified", "Derived", "Inferred", "Unknown"]}
EXTERNAL = {
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Money": {"type": "object"},
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/FactStatus": STATUS,
}


def resolve(node: Any) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in EXTERNAL:
                return copy.deepcopy(EXTERNAL[ref])
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target)
        return {k: resolve(v) for k, v in node.items() if k not in ("examples", "const")}
    if isinstance(node, list):
        return [resolve(n) for n in node]
    return node


def check(name: str, body: Any) -> None:
    jsonschema.validate(body, resolve({"$ref": f"#/components/schemas/{name}"}))


def test_score_variants_match_the_contract(api: Any, facts: Any) -> None:
    for scenario in (
        "spec-worked-example",
        "investments-unknown",
        "three-unknown",
        "stale-account",
    ):
        facts(scenario)
        r = api("")
        assert r.status_code == 200
        check("HealthScore", r.json())
    facts()
    check("HealthScoreSummary", api("/summary").json())
    for key in ("savings", "debt", "liquidity", "investments", "credit_score"):
        check("ComponentDetail", api(f"/components/{key}").json())


def test_history_and_explanation_match_the_contract(api: Any, facts: Any) -> None:
    data = facts("twelve-months")
    check("HistoryPage", api("/history").json())
    check("ChangeExplanation", api("/history/2026-11-30/explanation").json())
    check("Recomputation", api("/history/2026-10-31").json())
    data["at"]["2026-10-31"]["available"] = "1"
    changed = api("/history/2026-10-31").json()
    assert changed["changed_inputs"]
    check("Recomputation", changed)


def test_settings_match_the_contract(owner_client: Any) -> None:
    current = owner_client.get("/api/v1/health-score/settings").json()
    check("Settings", current)
    weights = {**current["weights"], "savings": "20", "debt": "30"}
    r = owner_client.put(
        "/api/v1/health-score/settings",
        {
            "weights": weights,
            "bands": [b for b in current["bands"] if b["component_key"] == "debt"],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        HTTP_IF_MATCH="1",
    )
    check("Settings", r.json())
    check("SettingsVersionPage", owner_client.get("/api/v1/health-score/settings/versions").json())
    reset = owner_client.post(
        "/api/v1/health-score/settings/reset", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())
    )
    check("Settings", reset.json())


def test_errors_are_problem_details(api: Any) -> None:
    r = api("", as_of="nope")
    assert r.status_code == 422 and r["Content-Type"].startswith("application/problem+json")
    assert {"code", "title", "detail"} <= set(r.json())


def test_no_endpoint_writes_a_financial_record() -> None:
    paths = SPEC["paths"]
    writes = {
        (p, m) for p, ops in paths.items() for m in ops if m in {"post", "put", "patch", "delete"}
    }
    assert writes == {
        ("/health-score/settings", "put"),
        ("/health-score/settings/reset", "post"),
    }
