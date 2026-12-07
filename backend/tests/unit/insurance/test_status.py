import datetime as dt

from pfm.insurance.domain.status import STATUS_LABELS, DueFact, EventFact, derive_status

D = dt.date
TODAY = D(2026, 12, 20)


def st(events=(), dues=(), term_end=None, renewed=False, today=TODAY):
    return derive_status(
        today=today, term_end=term_end, events=list(events), dues=list(dues), renewed=renewed
    )


DUE = D(2026, 12, 15)
GRACE = D(2027, 1, 14)


def due(paid=False, due_date=DUE, grace=GRACE, skipped=False):
    return DueFact(due_date, grace, paid, skipped)


def test_active_and_paid():
    assert st() == "active"
    assert st(dues=[due(paid=True)]) == "active"
    assert st(dues=[due(due_date=D(2026, 12, 25))]) == "active"  # not yet due
    assert st(dues=[due(skipped=True)]) == "active"


def test_grace_and_may_have_lapsed():
    assert st(dues=[due()]) == "in_grace"
    assert st(dues=[due()], today=D(2027, 1, 14)) == "in_grace"
    assert st(dues=[due()], today=D(2027, 1, 15)) == "may_have_lapsed"
    assert st(dues=[due(grace=None)]) == "in_grace"  # grace unknown: never assume lapse


def test_latest_unpaid_due_decides():
    older = due(due_date=D(2026, 6, 15), grace=D(2026, 7, 15))
    newer = due(due_date=D(2026, 12, 15), grace=D(2027, 1, 14))
    assert st(dues=[older, newer]) == "in_grace"


def test_closing_events_win():
    for kind, label in [
        ("matured", "matured"),
        ("surrendered", "surrendered"),
        ("cancelled", "cancelled"),
        ("free_look_cancelled", "cancelled"),
    ]:
        assert st(events=[EventFact(kind, D(2026, 1, 1))], dues=[due()]) == label


def test_lapse_and_revival():
    lapse = EventFact("lapse_confirmed", D(2026, 5, 1))
    revive = EventFact("revived", D(2026, 6, 1))
    assert st(events=[lapse]) == "lapsed"
    assert st(events=[lapse, revive]) == "active"
    later_lapse = EventFact("lapse_confirmed", D(2026, 7, 1))
    assert st(events=[revive, lapse, later_lapse]) == "lapsed"
    assert st(events=[EventFact("survival_benefit", D(2026, 1, 1))]) == "active"


def test_expired_not_silently_active():
    assert st(term_end=D(2026, 12, 19)) == "expired"
    assert st(term_end=D(2026, 12, 19), renewed=True) == "active"
    assert st(term_end=D(2026, 12, 20)) == "active"
    assert set(STATUS_LABELS) >= {"active", "in_grace", "may_have_lapsed", "lapsed", "expired"}
