"""T095: the template allow-list. No long digit runs, no PAN, amounts only on opt-in, deep links."""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal as Dec

import pytest

from pfm.notifications.domain import templates as t
from pfm.notifications.domain.types import ALERT_TYPES

TODAY = dt.date(2026, 12, 1)
NASTY = t.ItemFacts(
    dt.date(2026, 12, 5), "Acct 123456789012 ABCDE1234F 9876-5432-1098", Dec("99999.99")
)


@pytest.mark.parametrize("alert_type", ALERT_TYPES)
@pytest.mark.parametrize("opt_in", [False, True])
@pytest.mark.parametrize("many", [False, True])
def test_every_template_is_safe(alert_type, opt_in, many) -> None:
    items = [NASTY, NASTY] if many else [NASTY]
    msg = t.render(alert_type, items, TODAY, opt_in)
    text = f"{msg.title} {msg.body}"
    assert (
        not re.search(r"\d{9,}", text.replace(",", "").replace(" ", "").replace("-", "")) or opt_in
    )
    assert not re.search(r"[A-Z]{5}\d{4}[A-Z]", text)
    assert "123456789012" not in text and "9876" not in text
    assert msg.deep_link == t.DEEP_LINK[alert_type] and msg.deep_link.startswith("/")
    if not opt_in:
        assert "99,999" not in text and "Acct" not in text


def test_amount_and_payee_only_on_opt_in() -> None:
    plain = t.render("bill_reminder", [NASTY], TODAY, False)
    assert "₹" not in plain.body and plain.body == "A bill is due in 4 days."
    rich = t.render("bill_reminder", [NASTY], TODAY, True)
    assert "₹99,999.99" in rich.body and rich.body.startswith("Acct …")


def test_when_phrases() -> None:
    d = dt.date
    assert [
        t.when_phrase(x, TODAY)
        for x in (
            None,
            d(2026, 12, 1),
            d(2026, 12, 2),
            d(2026, 12, 9),
            d(2026, 11, 30),
            d(2026, 11, 20),
        )
    ] == ["soon", "today", "tomorrow", "in 8 days", "yesterday", "11 days ago"]


def test_unknown_alert_type_and_templates_use_only_allowed_placeholders() -> None:
    with pytest.raises(ValueError, match="No template"):
        t.render("nope", [], TODAY, False)
    for text in [*t._ONE.values(), *t._MANY.values()]:
        assert set(re.findall(r"{(\w+)}", text)) <= t.ALLOWED
