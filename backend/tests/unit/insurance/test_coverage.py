import datetime as dt
from decimal import Decimal as Dec

import pytest

from pfm.insurance.domain import coverage as cv
from pfm.insurance.domain import tax_feed as tf
from pfm.insurance.domain.access import (
    HIDDEN,
    GrantFact,
    PolicyParties,
    active_grant,
    resolve,
)

D = dt.date
NOW = dt.datetime(2026, 12, 7, tzinfo=dt.UTC)


def pol(pid, ptype, sum_assured=None, people=("a",), active=True, **kw):
    return cv.CoverPolicy(
        pid,
        ptype,
        kw.pop("provider_kind", "self_paid"),
        sum_assured,
        kw.pop("deductible", None),
        active,
        tuple(people),
        label=pid,
        **kw,
    )


def test_spec_scenario_1_and_5a():
    t1 = cv.target_amount(
        basis="income_multiple",
        parameter=Dec("10"),
        scope="person",
        income=Dec("2160000"),
        loans=None,
    )
    assert t1.amount == Dec("21600000.00") and t1.label == "Your target"
    assert cv.difference(t1.amount, Dec("10000000")) == Dec("11600000.00")
    t5 = cv.target_amount(
        basis="income_multiple_plus_loans",
        parameter=Dec("10"),
        scope="person",
        income=Dec("2160000"),
        loans=Dec("4000000"),
        source="rule_of_thumb",
    )
    assert t5.amount == Dec("25600000.00") and "rule of thumb" in t5.label
    assert cv.difference(t5.amount, Dec("10000000")) == Dec("15600000.00")


def test_unknown_inputs_named():
    r = cv.target_amount(
        basis="income_multiple_plus_loans",
        parameter=Dec("10"),
        scope="person",
        income=None,
        loans=None,
    )
    assert r.amount is None and r.missing == ("annual income", "outstanding loans")
    r = cv.target_amount(
        basis="income_multiple", parameter=Dec("3"), scope="person", income=None, loans=Dec("1")
    )
    assert r.amount is None and r.missing == ("annual income",)
    assert cv.difference(None, Dec("1")) is None and cv.difference(Dec("1"), None) is None


def test_fixed_bases():
    one = dict(parameter=Dec("1000000"), income=None, loans=None)
    assert cv.target_amount(basis="fixed_amount_per_family", scope="family", **one).amount == Dec(
        "1000000.00"
    )
    assert cv.target_amount(basis="fixed_amount", scope="family", **one).amount == Dec("1000000.00")
    assert cv.target_amount(
        basis="fixed_amount_per_person", scope="family", people=3, **one
    ).amount == Dec("3000000.00")
    assert cv.target_amount(
        basis="fixed_amount_per_person", scope="person", people=3, **one
    ).amount == Dec("1000000.00")
    with pytest.raises(ValueError):
        cv.target_amount(basis="x", scope="person", **one)
    assert cv.within_rule(Dec("12"), Dec("10"), Dec("15")) and not cv.within_rule(
        Dec("9"), Dec("10"), Dec("15")
    )


def test_person_cover_kinds_never_summed():
    policies = [
        pol("term", "term_life", Dec("10000000")),
        pol("grp", "group_life", Dec("500000")),
        pol("end", "endowment", Dec("300000")),
        pol("base", "health_individual", Dec("500000")),
        pol("fl", "health_floater", Dec("1000000"), people=("a", "b")),
        pol("top", "health_super_top_up", Dec("2000000"), deductible=Dec("500000")),
        pol("top2", "health_top_up", Dec("100000")),
        pol(
            "emp",
            "group_health",
            Dec("300000"),
            provider_kind="employer",
            condition_text="while employed",
        ),
        pol("pa", "personal_accident", Dec("100")),
        pol("ci", "critical_illness", Dec("200")),
        pol("gone", "term_life", Dec("1"), active=False),
        pol("car", "motor"),
        pol("other", "term_life", Dec("1"), people=("z",)),
    ]
    a = cv.person_cover("a", policies)
    assert [x.policy_id for x in a.life] == ["term", "grp", "end"]
    assert [x.kind for x in a.life] == ["term", "employer", "savings_plan"]
    assert [x.kind for x in a.health] == ["base", "base", "top_up", "top_up", "employer"]
    assert "deductible of 500000" in a.health[2].note and "not recorded" in a.health[3].note
    assert "employment" in a.health[4].note and a.health[1].note.startswith("Shared")
    assert len(a.personal_accident) == 1 and len(a.critical_illness) == 1
    assert not a.no_health_cover
    b = cv.person_cover("b", policies)
    assert [x.policy_id for x in b.health] == ["fl"]
    assert cv.person_cover("nobody", policies).no_health_cover
    assert cv.person_cover("a", [pol("t", "health_top_up", people=("a",))]).no_health_cover is False


def test_asset_cover_and_uninsured_since():
    today = D(2026, 12, 7)
    live = pol("m1", "motor", people=(), asset_ids=("car",), term_end=D(2027, 3, 1))
    ended = pol(
        "m0", "motor", people=(), asset_ids=("car",), term_end=D(2026, 11, 30), active=False
    )
    got = cv.asset_cover("car", "Car", [live, ended], today)
    assert got.insured and got.policy_ids == ("m1",) and got.until == D(2027, 3, 1)
    gone = cv.asset_cover("car", "Car", [ended], today)
    assert not gone.insured and gone.uninsured_since == D(2026, 12, 1) and "law" in gone.note
    assert cv.asset_cover("tv", "TV", [live], today).uninsured_since is None
    labelled = pol("g", "gadget", people=(), asset_labels=("Phone",))
    assert cv.asset_cover("x", "Phone", [labelled], today).insured
    open_ended = pol("h", "home", people=(), asset_ids=("flat",))
    assert cv.asset_cover("flat", "Flat", [open_ended], today).until is None
    assert cv.excluded_note([pol("u", "motor"), pol("k", "motor", Dec("1"))]) == ["u"]


def test_access_rules():
    parties = PolicyParties("p", "prop", ("payer",), ("kid",))
    kw = dict(parties=parties, grants=[], now=NOW)
    assert resolve(person_id="o", is_owner=True, **kw).can("nominees", write=True)
    prop = resolve(person_id="prop", is_owner=False, **kw)
    assert prop.can("nominees") and prop.can("details", write=True)
    kid = resolve(person_id="kid", is_owner=False, **kw)
    assert kid.can("details") and not kid.can("details", write=True) and not kid.can("nominees")
    assert resolve(person_id="payer", is_owner=False, **kw).can("premiums")
    stranger = resolve(person_id="x", is_owner=False, **kw)
    assert stranger == HIDDEN and not stranger.visible
    guest = resolve(person_id="kid", is_owner=False, is_guest=True, **kw)
    assert not guest.visible


def test_grants_add_exactly_their_areas():
    parties = PolicyParties("p", "prop", (), ())

    def g(**k):
        return GrantFact(
            **{
                **dict(
                    grantee_id="x",
                    policy_id="p",
                    area="premiums",
                    access="read",
                    expires_at=None,
                    revoked=False,
                ),
                **k,
            }
        )

    base = dict(person_id="x", is_owner=False, parties=parties, now=NOW)
    got = resolve(grants=[g()], **base)
    assert got.areas == {"premiums": "read"} and not got.can("premiums", write=True)
    assert resolve(grants=[g(access="read_write")], **base).can("premiums", write=True)
    assert resolve(grants=[g(expires_at=NOW - dt.timedelta(1))], **base) == HIDDEN
    assert resolve(grants=[g(revoked=True)], **base) == HIDDEN
    assert resolve(grants=[g(grantee_id="other")], **base) == HIDDEN
    assert resolve(grants=[g(policy_id="q")], **base) == HIDDEN
    assert resolve(grants=[g(area="bogus")], **base) == HIDDEN
    assert resolve(grants=[g(expires_at=NOW + dt.timedelta(1))], **base).can("premiums")
    # a read grant never downgrades read-write held through a role
    insured = PolicyParties("p", "x", (), ())
    both = resolve(
        person_id="x", is_owner=False, parties=insured, grants=[g(area="details")], now=NOW
    )
    assert both.can("details", write=True)
    assert active_grant(g(), NOW)
    # a grant on a member's own readable area upgrades to write
    kid = PolicyParties("p", "prop", (), ("x",))
    up = resolve(
        person_id="x",
        is_owner=False,
        parties=kid,
        grants=[g(area="details", access="read_write")],
        now=NOW,
    )
    assert up.can("details", write=True)
    # a nominee grant is a separate area
    nom = resolve(grants=[g(area="nominees")], **base)
    assert nom.can("nominees") and not nom.can("details")


def test_tax_helpers():
    assert tf.financial_year_bounds(2026) == (D(2026, 4, 1), D(2027, 3, 31))
    assert tf.age_on(None, D(2026, 4, 1)) is None
    assert tf.age_on(D(1966, 4, 1), D(2026, 4, 1)) == 60
    assert tf.age_on(D(1966, 4, 2), D(2026, 4, 1)) == 59
    hints = {"term_life": "80C", "health_floater": "80D", "motor": None}
    assert tf.section_hint("term_life", hints, "self", 40) == "80C"
    assert tf.section_hint("motor", hints, "self", 40) is None
    assert tf.section_hint("health_floater", hints, "spouse", 40) == "80D_self_family"
    assert tf.section_hint("health_floater", hints, "Father", 59) == "80D_parents"
    assert tf.section_hint("health_floater", hints, "mother", 60) == "80D_senior"
    assert tf.section_hint("health_floater", hints, "mother", None) == "80D_parents"
    assert tf.premium_ratio(Dec("10000"), Dec("1000000")) == Dec("0.0100")
    assert tf.premium_ratio(Dec("1"), None) is None and tf.premium_ratio(Dec("1"), Dec("0")) is None
