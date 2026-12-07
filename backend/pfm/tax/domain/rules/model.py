"""Typed rule-set objects parsed from validated JSON. Money is Decimal only (research R2).

No slab, rate, limit or date appears in code: everything here is read from the document."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator


class RuleSetInvalid(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class Slab:
    upto: Decimal | None
    rate: Decimal


@dataclass(frozen=True)
class Rebate:
    threshold: Decimal
    max: Decimal
    marginal_relief: bool


@dataclass(frozen=True)
class RegimeRules:
    name: str
    slabs: dict[str, tuple[Slab, ...]]
    senior_age: int | None
    standard_deduction: Decimal
    rebate: Rebate
    surcharge: tuple[tuple[Decimal, Decimal], ...]  # (above, rate), ascending
    cess_rate: Decimal


@dataclass(frozen=True)
class SectionRule:
    id: str
    name: str
    limit: Decimal | None
    group: str | None
    regimes: tuple[str, ...]
    qualifying_kinds: tuple[str, ...]
    age_variants: dict[str, Decimal]
    needs_classification: bool


@dataclass(frozen=True)
class ExemptionRule:
    id: str
    name: str
    regimes: tuple[str, ...]
    input: str
    max: Decimal | None


@dataclass(frozen=True)
class GainRule:
    id: str
    asset_type: str
    effective_from: dt.date
    effective_to: dt.date | None
    holding_months: int
    max_holding_months: int | None
    rate: Decimal | None
    exemption: Decimal
    setoff_order: int


@dataclass(frozen=True)
class AdvanceRules:
    threshold: Decimal
    instalments: tuple[tuple[dt.date, Decimal], ...]
    interest_rate_per_month: Decimal | None


@dataclass(frozen=True)
class RuleSet:
    assessment_year: int
    financial_year: int
    regimes: dict[str, RegimeRules]
    groups: dict[str, tuple[str, Decimal]]
    sections: dict[str, SectionRule]
    exemptions: dict[str, ExemptionRule]
    foreign_fields: tuple[str, ...]
    foreign_dates: tuple[str, ...]
    hp_self_occupied_limit: dict[str, Decimal]
    hp_let_out_percent: Decimal
    hp_loss_limit: dict[str, Decimal]
    gains: tuple[GainRule, ...]
    advance: AdvanceRules
    rounding: dict[str, Decimal] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@cache
def schema() -> dict[str, Any]:
    text = resources.files("pfm.tax.domain.rules").joinpath("schema.json").read_text("utf-8")
    parsed: dict[str, Any] = json.loads(text)
    return parsed


def canonical_json(content: dict[str, Any]) -> str:
    return json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(content: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(content).encode("utf-8")).hexdigest()


def schema_errors(content: Any) -> list[str]:
    validator = Draft202012Validator(schema())
    found = sorted(validator.iter_errors(content), key=lambda e: [str(p) for p in e.absolute_path])
    return [
        f"{'/'.join(str(p) for p in e.absolute_path) or '(document)'}: {e.message}" for e in found
    ]


def rule_ids(content: dict[str, Any]) -> list[str]:
    ids = [f"regimes.{r}" for r in content.get("regimes", {})]
    for key in ("groups", "sections", "capital_gains"):
        value = content.get(key, {})
        if isinstance(value, list):
            ids += [f"{key}.{g['id']}" for g in value]
        else:
            ids += [f"{key}.{k}" for k in value]
    ids += [f"exemptions.{e['id']}" for e in content.get("exemptions", [])]
    if "house_property" in content:
        ids.append("house_property")
    ids.append("advance_tax")
    return ids


def rules_without_source(content: dict[str, Any]) -> list[str]:
    sources = content.get("sources", {})
    return [i for i in rule_ids(content) if not sources.get(i)]


def _d(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _regime(name: str, raw: dict[str, Any]) -> RegimeRules:
    slabs = {
        band: tuple(Slab(_d(s["upto"]), Decimal(s["rate"])) for s in rows)
        for band, rows in raw["slabs_by_age_band"].items()
    }
    rb = raw["rebate"]
    return RegimeRules(
        name=name,
        slabs=slabs,
        senior_age=raw.get("senior_age"),
        standard_deduction=Decimal(raw["standard_deduction"]["salary"]),
        rebate=Rebate(Decimal(rb["threshold"]), Decimal(rb["max"]), rb["marginal_relief"]),
        surcharge=tuple(
            sorted((Decimal(s["above"]), Decimal(s["rate"])) for s in raw["surcharge"])
        ),
        cess_rate=Decimal(raw["cess"]["rate"]),
    )


def parse(content: dict[str, Any]) -> RuleSet:
    """Validate then build the typed rule set. Raises RuleSetInvalid with every error."""
    errors = schema_errors(content)
    if errors:
        raise RuleSetInvalid(errors)
    hp = content.get("house_property", {})
    zero = {"old": Decimal(0), "new": Decimal(0)}
    foreign = content.get("foreign_reporting", {})
    adv = content["advance_tax"]
    interest = adv.get("interest")
    return RuleSet(
        assessment_year=content["assessment_year"],
        financial_year=content["financial_year"],
        regimes={n: _regime(n, r) for n, r in content["regimes"].items()},
        groups={k: (v["name"], Decimal(v["limit"])) for k, v in content.get("groups", {}).items()},
        sections={
            k: SectionRule(
                k,
                v["name"],
                _d(v.get("limit")),
                v.get("group"),
                tuple(v["regimes"]),
                tuple(v["qualifying_kinds"]),
                {a: Decimal(x) for a, x in v.get("age_variants", {}).items()},
                bool(v.get("needs_classification", False)),
            )
            for k, v in content["sections"].items()
        },
        exemptions={
            e["id"]: ExemptionRule(
                e["id"], e["name"], tuple(e["regimes"]), e["input"], _d(e.get("max"))
            )
            for e in content.get("exemptions", [])
        },
        foreign_fields=tuple(foreign.get("fields", ())),
        foreign_dates=tuple(foreign.get("dates", ())),
        hp_self_occupied_limit={
            k: Decimal(v) for k, v in hp.get("self_occupied_interest_limit", zero).items()
        },
        hp_let_out_percent=Decimal(hp.get("let_out_standard_deduction_percent", "0")),
        hp_loss_limit={k: Decimal(v) for k, v in hp.get("loss_setoff_limit", zero).items()},
        gains=tuple(
            GainRule(
                g["id"],
                g["asset_type"],
                dt.date.fromisoformat(g["effective_from"]),
                dt.date.fromisoformat(g["effective_to"]) if g.get("effective_to") else None,
                g["holding_months"],
                g.get("max_holding_months"),
                _d(g["rate"]),
                Decimal(g["exemption"]),
                g["setoff_order"],
            )
            for g in content["capital_gains"]
        ),
        advance=AdvanceRules(
            Decimal(adv["threshold"]),
            tuple(
                (dt.date.fromisoformat(i["date"]), Decimal(i["cumulative_percent"]))
                for i in adv["instalments"]
            ),
            Decimal(interest["rate_per_month"]) if interest else None,
        ),
        rounding={r["step"]: Decimal(r["to"]) for r in content.get("rounding", [])},
        sources=content["sources"],
        raw=content,
    )
