"""Fake ports driven by a small synthetic JSON scenario (T004, T010, T068).

Used by the unit and acceptance tests and by `seed_health_fixture`. The scenario holds only
invented figures. Optional `"at": {"YYYY-MM-DD": {...}}` replaces values for one as-of date."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from pfm.health.application import ports as p
from pfm.health.domain.types import Reason, StaleAccount, Unknown

ZERO = Decimal(0)
FIXTURES = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "anonymised" / "f13"


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return data


class FixturePorts:
    """One object that answers every port from the scenario (mutate `data` to change facts)."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def _on(self, q: p.Query) -> dict[str, Any]:
        return {**self.data, **self.data.get("at", {}).get(q.as_of.isoformat(), {})}

    def _dec(self, d: dict[str, Any], key: str) -> Decimal | None:
        return None if d.get(key) is None else Decimal(str(d[key]))

    def monthly(self, q: p.Query, months: list[str]) -> list[p.MonthFlow] | Unknown:
        d = self._on(q)
        out = []
        for month in months:
            row = d.get("months", {}).get(month, {})
            out.append(
                p.MonthFlow(
                    month,
                    Decimal(row.get("income", "0")),
                    Decimal(row.get("expenses", "0")),
                    Decimal(row.get("uncategorised", "0")),
                )
            )
        return out

    def tiers(self, q: p.Query) -> p.Tiers | Unknown:
        d = self._on(q)
        return p.Tiers(
            Decimal(d["available"]),
            Decimal(d["notice"]),
            int(d.get("unvalued_items", 0)),
            bool(d.get("held_by_other", False)),
        )

    def totals(self, q: p.Query) -> p.Assets | Unknown:
        d = self._on(q)
        return p.Assets(
            Decimal(d["total_assets"]),
            Decimal(d["investments"]),
            int(d.get("unvalued_investments", 0)),
            tuple(d.get("uncovered_types", ())),
            bool(d.get("held_by_other", False)),
        )

    def emis(self, q: p.Query, months: list[str]) -> p.Emis | Unknown:
        d = self._on(q)
        emi = Decimal(d["emi_monthly"])
        return p.Emis({m: emi for m in months}, emi, int(d.get("unknown_loans", 0)))

    def average(self, q: p.Query, months: int = 6) -> p.EssentialSpend | None:
        value = self._dec(self._on(q), "essential_avg")
        return None if value is None else p.EssentialSpend(value, months)

    def stale_accounts(self, q: p.Query, days: int = 35) -> list[StaleAccount]:
        return [
            StaleAccount(s["account_id"], s["name"], dt.date.fromisoformat(s["last_reconciled"]))
            for s in self._on(q).get("stale", [])
        ]

    def overall(self, q: p.Query) -> p.CardUtilisation | Unknown:
        row = self._on(q).get("utilisation")
        if row is None:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        return p.CardUtilisation(Decimal(row["used"]), Decimal(row["limit"]))

    def cover(self, q: p.Query) -> p.InsuranceCover | Unknown:
        row = self._on(q).get("insurance")
        if row is None:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        return p.InsuranceCover(Decimal(row["cover"]), Decimal(row["target"]))

    def latest(self, q: p.Query) -> p.CreditScoreReading | Unknown:
        row = self._on(q).get("credit_score")
        if row is None:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        return p.CreditScoreReading(
            Decimal(row["score"]),
            Decimal(row.get("min", "300")),
            Decimal(row.get("max", "900")),
            dt.date.fromisoformat(row["report_date"]),
        )

    def progress(self, q: p.Query) -> p.GoalsStatus | Unknown:
        row = self._on(q).get("goals")
        if row is None:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        return p.GoalsStatus(int(row["on_track"]), int(row["active"]))


def fixture_ports(data: dict[str, Any]) -> p.Ports:
    fake = FixturePorts(data)
    return p.Ports(
        cash_flow=fake,
        liquidity=fake,
        assets=fake,
        debt=fake,
        essential=fake,
        freshness=fake,
        card_utilisation=fake,
        insurance=fake,
        credit_score=fake,
        goals=fake,
    )
