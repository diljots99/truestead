"""T020, T029, T036, T044, T054, T065, T073, T079, T083: responses match specs/010 openapi.yaml.

Each response is validated against its component schema from the contract (references inside the
file resolved; the F01 Money, Problem and FactStatus shapes are checked by their own tests).
"""

from __future__ import annotations

import copy
from typing import Any

import jsonschema
import pytest
import yaml
from django.conf import settings

from tests.integration.accounts.conftest import inr
from tests.integration.networth.conftest import api, sources  # noqa: F401
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db

SPEC = yaml.safe_load(
    (settings.BASE_DIR.parent / "specs/010-net-worth-dashboard/contracts/openapi.yaml").read_text(
        encoding="utf-8"
    )
)
MONEY = {
    "type": "object",
    "required": ["amount", "currency"],
    "properties": {
        "amount": {"type": "string", "pattern": r"^-?[0-9]+(\.[0-9]+)?$"},
        "currency": {"type": "string"},
    },
}
STATUS = {"type": "string", "enum": ["Verified", "Derived", "Inferred", "Unknown"]}
EXTERNAL = {
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Money": MONEY,
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/FactStatus": STATUS,
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Problem": {"type": "object"},
}


def resolve(node: Any, seen: tuple[str, ...] = ()) -> Any:
    """Inline every $ref; open the object schemas the implementation extends (extra fields are fine
    except where the contract says additionalProperties: false)."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in EXTERNAL:
                return copy.deepcopy(EXTERNAL[ref])
            if ref in seen:  # a recursive schema (nested lines): the nested level is checked as any
                return {}
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target, (*seen, ref))
        return {k: resolve(v, seen) for k, v in node.items() if k not in ("examples", "const")}
    if isinstance(node, list):
        return [resolve(n, seen) for n in node]
    return node


def check(schema_name: str, body: Any) -> None:
    schema = resolve({"$ref": f"#/components/schemas/{schema_name}"})
    jsonschema.validate(body, schema)


@pytest.fixture
def household_data(register: Any, accounts: dict[str, Any]) -> None:
    created = register(nickname="HDFC", opening_balance=inr("5000.00")).json()
    register(nickname="Mystery", institution_code="SBI", last4="4321", opening_balance=None)
    import datetime as dt

    from pfm.accounts.infrastructure.models import FinancialAccount
    from pfm.ledger.infrastructure.models import LedgerAccount

    bank = LedgerAccount.objects.get(
        id=FinancialAccount.objects.get(id=created["id"]).ledger_account_id
    )
    post_entry(
        dt.date(2026, 11, 1),
        [(accounts["income"], "C", "1000"), (bank, "D", "1000")],
        kind="income",
    )
    post_entry(dt.date(2026, 11, 2), [(accounts["expenses"], "D", "400"), (bank, "C", "400")])


def test_dashboard(api: Any, household_data: None) -> None:  # noqa: F811
    check("Dashboard", api("").json())
    check("Dashboard", api("", as_of="2026-10-31").json())


def test_balance_sheet_lines_unknowns_freshness_liquidity(api: Any, household_data: None) -> None:  # noqa: F811
    check("BalanceSheet", api("/balance-sheet").json())
    check("ItemPage", api("/lines/assets.bank_and_cash").json())
    for u in api("/unknowns").json():
        check("UnknownItem", u)
    assert api("/unknowns").json()
    check("Freshness", api("/freshness").json())
    check("Liquidity", api("/liquidity").json())


def test_cash_flow_history_explanation_forecast(api: Any, household_data: None) -> None:  # noqa: F811
    check("CashFlowSeries", api("/cash-flow").json())
    check("CashFlowMonth", api("/cash-flow/2026-11").json())
    check("History", api("/history").json())
    check(
        "ChangeExplanation",
        api("/history/explanation", period_start="2026-10-31", period_end="2026-11-30").json(),
    )
    check("ForecastTile", api("/forecast-tile").json())


def test_shared_headline_schema_has_no_items_or_links() -> None:
    schema = SPEC["components"]["schemas"]["SharedHeadline"]
    assert schema["additionalProperties"] is False
    assert not {"items", "lines", "links", "source"} & set(schema["properties"])


def test_every_dashboard_get_is_no_store(api: Any, household_data: None) -> None:  # noqa: F811
    for path in (
        "",
        "/balance-sheet",
        "/unknowns",
        "/freshness",
        "/liquidity",
        "/cash-flow",
        "/history",
        "/forecast-tile",
    ):
        assert api(path)["Cache-Control"] == "private, no-store"
