from __future__ import annotations

from typing import Any

import pytest

from pfm.tax.domain.rules import model


def test_parse_reads_every_value_as_decimal(rules: model.RuleSet) -> None:
    assert rules.regimes["old"].rebate.max == 10000
    assert rules.sections["s_health"].age_variants["senior"] == 50000
    assert rules.advance.interest_rate_per_month == model.Decimal("0.01")
    assert rules.rounding["taxable_income"] == 10
    assert rules.foreign_fields == ("holding", "country", "value")


def test_missing_keys_are_rejected_with_every_error(content: dict[str, Any]) -> None:
    del content["regimes"]
    del content["sources"]
    with pytest.raises(model.RuleSetInvalid) as err:
        model.parse(content)
    assert len(err.value.errors) == 2


def test_unknown_rule_kind_and_bad_money_are_rejected(content: dict[str, Any]) -> None:
    content["surprise"] = 1
    content["advance_tax"]["threshold"] = "12.5.1"
    errors = model.schema_errors(content)
    assert any("surprise" in e for e in errors)
    assert any("advance_tax/threshold" in e for e in errors)


def test_rules_without_source_are_listed(content: dict[str, Any]) -> None:
    del content["sources"]["sections.s_health"]
    del content["sources"]["house_property"]
    assert model.rules_without_source(content) == ["sections.s_health", "house_property"]


def test_hash_is_stable_across_key_order(content: dict[str, Any]) -> None:
    import copy

    shuffled = dict(reversed(list(copy.deepcopy(content).items())))
    assert model.content_hash(content) == model.content_hash(shuffled)
    content["rounding"][0]["to"] = "5"
    assert model.content_hash(content) != model.content_hash(shuffled)


def test_optional_blocks_default(content: dict[str, Any]) -> None:
    for key in ("house_property", "foreign_reporting", "groups", "exemptions", "rounding"):
        content.pop(key)
    content["sections"]["s_invest"]["group"] = None
    content["advance_tax"]["interest"] = None
    rs = model.parse(content)
    assert rs.hp_let_out_percent == 0
    assert rs.advance.interest_rate_per_month is None
    assert rs.exemptions == {}
    assert rs.rounding == {}
    assert "house_property" not in model.rule_ids(content)
