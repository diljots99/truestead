"""Pure goals domain logic: policy, rates, status, projection, required, inflation, and more."""

from __future__ import annotations

import ast
import datetime as dt
import pathlib
import uuid
from decimal import Decimal as D

from pfm.goals.domain import (
    assumptions,
    contributions,
    emergency,
    inflation,
    overview,
    policy,
    progress,
    projection,
    rates,
    required,
    status,
    waterfall,
)
from pfm.goals.domain.types import (
    ASSET_TYPES,
    Scope,
    add_months,
    ceil_paisa,
    last_completed_months,
    month_key,
    months_between,
    round_paisa,
)

A, B, C = (uuid.UUID(int=i) for i in (1, 2, 3))
NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


def facts(scope: Scope, owner: uuid.UUID | None, creator: uuid.UUID, shared: bool = False):
    return policy.GoalFacts(scope, owner, creator, shared)


class TestPolicy:
    def test_access(self) -> None:
        owner, member = policy.Viewer(A, True), policy.Viewer(B, False)
        assert policy.access(facts(Scope.PERSONAL, C, C), owner) is policy.Access.FULL
        assert policy.access(facts(Scope.PERSONAL, B, B), member) is policy.Access.FULL
        assert policy.access(facts(Scope.PERSONAL, C, C), member) is policy.Access.NONE
        assert policy.access(facts(Scope.HOUSEHOLD, None, A, True), member) is policy.Access.FULL
        assert policy.access(facts(Scope.HOUSEHOLD, None, B), member) is policy.Access.FULL
        hidden = facts(Scope.HOUSEHOLD, None, A)
        assert policy.access(hidden, member) is policy.Access.NONE
        assert policy.access(hidden, member, True) is policy.Access.OWN_ONLY

    def test_create_manage_share(self) -> None:
        owner, member = policy.Viewer(A, True), policy.Viewer(B, False)
        assert policy.can_create(Scope.HOUSEHOLD, None, owner)
        assert not policy.can_create(Scope.HOUSEHOLD, None, member)
        assert not policy.can_create(Scope.HOUSEHOLD, B, owner)
        assert policy.can_create(Scope.PERSONAL, B, member)
        assert not policy.can_create(Scope.PERSONAL, A, member)
        assert policy.can_manage(facts(Scope.HOUSEHOLD, None, A), owner)
        assert policy.can_manage(facts(Scope.PERSONAL, B, B), member)
        assert not policy.can_manage(facts(Scope.HOUSEHOLD, None, B), member)
        assert policy.can_set_shared(owner) and not policy.can_set_shared(member)

    def test_can_contribute(self) -> None:
        owner, member = policy.Viewer(A, True), policy.Viewer(B, False)
        personal, house = facts(Scope.PERSONAL, B, B), facts(Scope.HOUSEHOLD, None, A)
        assert not policy.can_contribute(personal, member, False)
        assert policy.can_contribute(personal, member, True)
        assert not policy.can_contribute(personal, owner, True)
        assert policy.can_contribute(house, owner, True)
        assert not policy.can_contribute(house, member, True)
        assert policy.can_contribute(house, member, True, has_contribution=True)


class TestRates:
    defaults = {"cash_savings": D("0.03"), "equity": D("0.10")}

    def test_order(self) -> None:
        day = dt.date(2026, 11, 30)
        r = rates.resolve
        assert r(rates.SourceRates("equity"), self.defaults, {"equity": D("0.2")}, day).origin == (
            rates.Origin.GOAL_OVERRIDE
        )
        live = r(
            rates.SourceRates("cash_savings", D("0.07"), dt.date(2027, 1, 1)),
            self.defaults,
            {},
            day,
        )
        assert live.origin is rates.Origin.CONTRACTUAL and live.after_maturity_rate == D("0.03")
        open_ended = r(rates.SourceRates("cash_savings", D("0.07")), self.defaults, {}, day)
        assert open_ended.origin is rates.Origin.CONTRACTUAL
        matured = r(
            rates.SourceRates("cash_savings", D("0.07"), dt.date(2026, 1, 1)),
            self.defaults,
            {},
            day,
        )
        assert matured.rate == D("0.03") and matured.origin is rates.Origin.HOUSEHOLD_DEFAULT
        assert r(rates.SourceRates("x", None, None, D("0.04")), {}, {}, day).origin == (
            rates.Origin.ACCOUNT_RATE
        )
        assert r(rates.SourceRates("x", None, None, None, D("0.05")), {}, {}, day).origin == (
            rates.Origin.DECLARED
        )
        assert r(rates.SourceRates("retirement"), {"retirement": D("0.08")}, {}, day).origin == (
            rates.Origin.RATE_UNKNOWN
        )
        assert r(rates.SourceRates("equity"), self.defaults, {}, day).rate == D("0.10")
        assert r(rates.SourceRates("mystery"), self.defaults, {}, day).origin == (
            rates.Origin.RATE_UNKNOWN
        )


class TestStatusAndProjection:
    day = dt.date(2026, 11, 30)

    def run(self, months: int | None, outcome=projection.Outcome.REACHED) -> projection.Run:
        return projection.Run(outcome, months, None, D(0))

    def test_standing(self) -> None:
        s = status.standing
        assert s(None, None, target_date_passed=False) is status.Standing.NONE
        assert s(None, 5, target_date_passed=True) is status.Standing.OVERDUE
        assert s(None, 5, target_date_passed=False) is status.Standing.UNKNOWN
        already = self.run(0, projection.Outcome.ALREADY)
        assert s(already, 5, target_date_passed=False) is status.Standing.AHEAD
        assert s(self.run(None), 5, target_date_passed=False) is status.Standing.BEHIND
        assert s(self.run(3), 5, target_date_passed=False) is status.Standing.AHEAD
        assert s(self.run(5), 5, target_date_passed=False) is status.Standing.ON_TRACK
        assert s(self.run(6), 5, target_date_passed=False) is status.Standing.BEHIND

    def test_simulate(self) -> None:
        src = [projection.SimSource(D("1000"), D("0.12"))]
        assert projection.simulate(src, D(0), D(500), self.day).outcome is (
            projection.Outcome.ALREADY
        )
        run = projection.simulate(src, D("100"), D("2000"), self.day)
        assert run.outcome is projection.Outcome.REACHED and run.completion is not None
        none = projection.simulate([], D(0), D(10), self.day)
        assert none.outcome is projection.Outcome.NOT_REACHED
        far = projection.simulate([], D("1"), D("10000000"), self.day, horizon=3)
        assert far.outcome is projection.Outcome.BEYOND_HORIZON
        flat = projection.simulate(src, D("500"), D("2000"), self.day, growth=False)
        assert flat.months == 2

    def test_maturity_and_future_value(self) -> None:
        src = [projection.SimSource(D("1000"), D("0.12"), matures_in=1, after_rate=D(0))]
        grown = projection.future_value(src, 3)
        assert D("1000") < grown < D("1010")
        assert projection.future_value(src, 3, growth=False) == D("1000")
        assert projection.monthly_rate(D(0)) == D(0)
        assert projection.months_to(self.day, dt.date(2027, 2, 1)) == 3

    def test_required(self) -> None:
        src = [projection.SimSource(D("0"), D("0"))]
        assert required.required_contribution(src, D("1200"), 0, D(0)) == D(0)
        assert required.required_contribution(src, D("1200"), 12, D(0)) == D("100.00")
        assert required.required_contribution(src, D("1200"), 12, D("0.01"), growth=False) == D(
            "100.00"
        )
        assert required.required_contribution(src, D("0"), 12, D("0.01")) == D(0)
        with_growth = required.required_contribution(src, D("1200"), 12, D("0.01"))
        assert D("90") < with_growth < D("100")
        assert with_growth == ceil_paisa(with_growth)


class TestSmallPieces:
    def test_inflation(self) -> None:
        assert inflation.future_target(D("100"), None, 12) == D("100.00")
        assert inflation.future_target(D("100"), D(0), 12) == D("100.00")
        assert inflation.future_target(D("100"), D("0.1"), 0) == D("100.00")
        assert inflation.future_target(D("100"), D("0.1"), 12) == D("110.00")

    def test_emergency(self) -> None:
        assert emergency.computed_target(6, None, D(1)) is None
        assert emergency.computed_target(6, D(1), None) is None
        assert emergency.computed_target(6, D("100"), D("50")) == D("900.00")
        assert emergency.effective_target(D(5), None) == D(5)
        assert emergency.effective_target(D(5), D(9)) == D(9)
        prev = emergency.Inputs(6, D("100"), D("50"))
        assert emergency.cause(None, prev) == {}
        now = emergency.Inputs(9, D("120"), D("60"))
        c = emergency.cause(prev, now)
        total = sum(D(v) for v in c.values())
        assert total == D("9") * D("180") - D("6") * D("150")

    def test_contributions(self) -> None:
        assert contributions.average([D(1)]) is None
        assert contributions.average([]) is None
        assert contributions.average([D(100), D(-50)]) == D("25.00")

    def test_progress(self) -> None:
        srcs = [
            progress.CountedSource("a", "account", "A", D(10)),
            progress.CountedSource("b", "account", "B", None, "no_balance"),
            progress.CountedSource("c", "account", "C", D(5), None, "ineligible"),
        ]
        p = progress.compute(srcs, D(40))
        assert p.total == D(10) and p.percent == D("25.0") and p.excludes_unknown
        assert p.unknown_keys == ("b",) and p.excluded_keys == ("c",)
        assert progress.compute([], None).no_money_linked
        assert progress.percent_of(D(1), D(0)) is None

    def test_overview(self) -> None:
        rows = [
            overview.Row(A, 2, D(100)),
            overview.Row(B, 1, None),
            overview.Row(C, 3, D(5), "overdue"),
        ]
        o = overview.build(rows, D(60), None)
        assert o.required_total == D(100) and o.gap_vs_savings == D(40)
        assert o.gap_vs_income is None and o.included == (A,)
        assert dict(o.excluded) == {B: "not_projectable", C: "overdue"}
        full = overview.build(rows, None, D(30))
        assert full.gap_vs_savings is None and full.gap_vs_income == D(70)
        assert overview.reorder({A: 1, B: 5}, [B, A]) == {B: 1, A: 5}

    def test_assumptions(self) -> None:
        info = [assumptions.SourceRateInfo("S", D("0.05"), rates.Origin.RATE_UNKNOWN)]
        grown = assumptions.build(
            contribution_basis="b", contribution=None, sources=info, horizon_months=600,
            target_basis="fixed", inflation_rate=D("0.06"),
        )  # fmt: skip
        kinds = [a.kind for a in grown]
        assert kinds[0] == "contribution" and "inflation" in kinds
        assert grown[0].value == "unknown" and grown[1].source == "rate unknown"
        flat = assumptions.build(
            contribution_basis="b", contribution=D(5), sources=info, horizon_months=1,
            target_basis="t", growth=False,
        )  # fmt: skip
        assert flat[1].value == "0" and flat[1].source == "no_growth_run"

    def test_types_helpers(self) -> None:
        assert round_paisa(D("1.005")) == D("1.01") and ceil_paisa(D("1.001")) == D("1.01")
        assert add_months(dt.date(2026, 11, 30), 3) == dt.date(2027, 2, 1)
        assert months_between(dt.date(2026, 1, 31), dt.date(2026, 3, 1)) == 2
        assert month_key(dt.date(2026, 3, 9)) == "2026-03"
        assert last_completed_months(dt.date(2026, 2, 10), 3) == ["2025-11", "2025-12", "2026-01"]
        assert "cash_savings" in ASSET_TYPES


class TestWaterfall:
    def claim(self, n: int, prio: int, amount: str, goal: int | None = None):
        return waterfall.Claim(
            uuid.UUID(int=100 + n), uuid.UUID(int=goal or 200 + n), A, B, D(amount), prio, NOW
        )

    def test_lowest_priority_loses_cover(self) -> None:
        hi, lo = self.claim(1, 1, "70"), self.claim(2, 2, "70")
        out = waterfall.allocate([lo, hi], {(A, B): D("100")})
        assert out[hi.earmark_id].counted == D("70")
        assert out[lo.earmark_id] == waterfall.Counted(D("30"), D("40"))

    def test_unknown_cover(self) -> None:
        one = self.claim(1, 1, "5")
        assert waterfall.allocate([one], {})[one.earmark_id] == waterfall.Counted(None, None)

    def test_negative_cover_counts_zero(self) -> None:
        one = self.claim(1, 1, "5")
        assert waterfall.allocate([one], {(A, B): D("-3")})[one.earmark_id].counted == D(0)

    def test_position(self) -> None:
        pos = waterfall.account_position({B: D("100"), C: D("50")}, [self.claim(1, 1, "130")])
        assert pos.free == D("50") and pos.over_earmarked == D("30") and pos.is_over
        assert not waterfall.account_position({B: D(5)}, []).is_over


def test_domain_has_no_floats_or_framework_imports() -> None:
    root = pathlib.Path(policy.__file__).parent
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                assert not isinstance(node.value, float), path.name
            if isinstance(node, ast.ImportFrom | ast.Import):
                names = [a.name for a in node.names] + [getattr(node, "module", "") or ""]
                assert not any(n.split(".")[0] in ("django", "rest_framework") for n in names)
