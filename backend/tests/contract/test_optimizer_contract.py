"""T022, T082: optimizer responses match specs/015 openapi.yaml; nothing in it can move money.

Every success response is validated against its component schema (references resolved; the F01
Money and Problem shapes are checked by their own tests). Every result carries a disclaimer and
assumptions, and every money field is the F01 `Money` object.
"""

from __future__ import annotations

import copy
import re
import uuid
from typing import Any

import jsonschema
import pytest
import yaml
from django.conf import settings
from rest_framework.test import APIClient

from tests.integration.loans.conftest import actor, audit, bank, folks, make_loan  # noqa: F401

pytestmark = pytest.mark.django_db
SPEC = yaml.safe_load(
    (settings.BASE_DIR.parent / "specs/015-emi-optimizer/contracts/openapi.yaml").read_text(
        encoding="utf-8"
    )
)
BASE = "/api/v1/optimizer"
MONEY = {
    "type": "object",
    "required": ["amount", "currency"],
    "properties": {"amount": {"type": "string"}, "currency": {"type": "string"}},
}
EXTERNAL = {
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Money": MONEY,
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Problem": {"type": "object"},
    "#/components/schemas/Problem": {"type": "object"},
}
PAYMENT_LIKE = re.compile(
    r"(^|[_/-])(pay|payment|payments|checkout|disburse|remit|transfer|card_number|account_number|"
    r"ifsc|upi|cvv|pan)($|[_/-])",
    re.IGNORECASE,
)


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}


def resolve(node: Any, seen: tuple[str, ...] = ()) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in EXTERNAL:
                return copy.deepcopy(EXTERNAL[ref])
            if ref in seen:
                return {}
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target, (*seen, ref))
        out = {k: resolve(v, seen) for k, v in node.items() if k not in ("examples", "const")}
        if out.pop("nullable", False):  # OpenAPI 3.0 nullable -> JSON Schema
            return {"anyOf": [out, {"type": "null"}]}
        return out
    if isinstance(node, list):
        return [resolve(n, seen) for n in node]
    return node


def valid(response: Any, path: str, method: str = "get") -> Any:
    operation = SPEC["paths"][path][method]
    code = next(c for c in operation["responses"] if str(c).startswith("2"))
    assert response.status_code == int(code), response.content
    schema = operation["responses"][code].get("content", {}).get("application/json", {})
    if not schema:
        return None
    errs = [
        f"{list(e.absolute_path)}: {e.message[:120]}"
        for e in jsonschema.Draft202012Validator(resolve(schema["schema"])).iter_errors(
            response.json()
        )
    ]
    if errs:
        raise AssertionError((path, errs[:12]))
    return response.json()


def property_names(node: Any) -> set[str]:
    names: set[str] = set()
    if isinstance(node, dict):
        names |= set(node.get("properties", {}))
        for value in node.values():
            names |= property_names(value)
    elif isinstance(node, list):
        for value in node:
            names |= property_names(value)
    return names


def money_fields(body: Any, path: str = "") -> list[tuple[str, Any]]:
    """Every dict that looks like money must be exactly {amount, currency}."""
    found: list[tuple[str, Any]] = []
    if isinstance(body, dict):
        if "amount" in body and "currency" in body:
            found.append((path, body))
        for k, v in body.items():
            found += money_fields(v, f"{path}.{k}")
    elif isinstance(body, list):
        for i, v in enumerate(body):
            found += money_fields(v, f"{path}[{i}]")
    return found


def test_no_schema_property_resembles_a_payment() -> None:
    assert {n for n in property_names(SPEC) if PAYMENT_LIKE.search(n)} == set()
    paths = " ".join(SPEC["paths"])
    assert not PAYMENT_LIKE.search(paths.replace("/optimizer/", " "))


def test_every_endpoint_matches_the_contract(owner_client: APIClient, make_loan: Any) -> None:  # noqa: F811
    make_loan()
    valid(owner_client.get(f"{BASE}/capacity"), "/optimizer/capacity")
    costs = valid(owner_client.get(f"{BASE}/loan-costs"), "/optimizer/loan-costs")
    assert costs["disclaimer"] and costs["assumptions"]
    result = valid(
        owner_client.post(
            f"{BASE}/evaluations", {"mode": "lump_sum", "amount": "100000"}, format="json"
        ),
        "/optimizer/evaluations",
        "post",
    )
    assert result["disclaimer"] and result["assumptions"]
    for path, node in money_fields(result):
        assert set(node) == {"amount", "currency"} and node["currency"] == "INR", path
    monthly = owner_client.post(
        f"{BASE}/evaluations", {"mode": "monthly_extra", "monthly_extra": "10000"}, format="json"
    )
    valid(monthly, "/optimizer/evaluations", "post")
    saved = valid(
        owner_client.post(
            f"{BASE}/analyses",
            {"title": "A", "request": {"mode": "lump_sum", "amount": "100000"}},
            format="json",
            **key(),
        ),
        "/optimizer/analyses",
        "post",
    )
    valid(owner_client.get(f"{BASE}/analyses"), "/optimizer/analyses")
    valid(owner_client.get(f"{BASE}/analyses/{saved['id']}"), "/optimizer/analyses/{id}")
    valid(
        owner_client.get(f"{BASE}/analyses/{saved['id']}/recomputation"),
        "/optimizer/analyses/{id}/recomputation",
    )
    loan_id = result["loan_costs"][0]["loan_id"]
    plan = valid(
        owner_client.post(
            f"{BASE}/plans",
            {
                "name": "P",
                "analysis_id": saved["id"],
                "items": [{"loan_id": loan_id, "planned_amount": "50000"}],
                "monthly_extra": "5000",
            },
            format="json",
            **key(),
        ),
        "/optimizer/plans",
        "post",
    )
    valid(owner_client.get(f"{BASE}/plans"), "/optimizer/plans")
    valid(owner_client.get(f"{BASE}/plans/{plan['id']}"), "/optimizer/plans/{id}")
    valid(
        owner_client.patch(f"{BASE}/plans/{plan['id']}", {"note": "n"}, format="json"),
        "/optimizer/plans/{id}",
        "patch",
    )
    valid(owner_client.get(f"{BASE}/settings"), "/optimizer/settings")
    valid(
        owner_client.put(f"{BASE}/settings", {"rollover_assumed": True}, format="json"),
        "/optimizer/settings",
        "put",
    )
    entry = {"person_id": str(uuid.uuid4()), "assessment_year": "2027-28", "regime": "old"}
    valid(
        owner_client.put(f"{BASE}/tax-inputs", entry, format="json"), "/optimizer/tax-inputs", "put"
    )
    valid(owner_client.get(f"{BASE}/tax-inputs"), "/optimizer/tax-inputs")
    valid(
        owner_client.delete(f"{BASE}/analyses/{saved['id']}"), "/optimizer/analyses/{id}", "delete"
    )
