"""T135: redaction examples."""

from __future__ import annotations

import pytest

from pfm.categorisation.domain.redact import redact


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("ZOMATO ORDER 12345678", "ZOMATO ORDER [number]"),
        ("Pay to asha.k@gmail.com now", "Pay to [email] now"),
        ("UPI/DR/ramesh.kumar@okhdfc/lunch", "UPI/DR/ra**@okhdfc/lunch"),
        ("Call +91 98765 43210 today", "Call [number] today"),
        ("", ""),
    ],
)
def test_redaction_examples(raw: str, clean: str) -> None:
    assert redact(raw) == clean


def test_short_numbers_stay() -> None:
    assert redact("Shop 4521") == "Shop 4521"
