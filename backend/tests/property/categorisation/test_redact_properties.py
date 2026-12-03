"""T135: redaction never lets personal data through, for any input."""

from __future__ import annotations

import re

from hypothesis import given
from hypothesis import strategies as st

from pfm.categorisation.domain.redact import redact

TEXT = st.text(alphabet=st.characters(codec="ascii"), max_size=80)


@given(TEXT)
def test_no_long_digit_runs_emails_or_phone_numbers(raw: str) -> None:
    out = redact(raw)
    assert not re.search(r"\d{5,}", out)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", out)
    assert not re.search(r"\+?\d[\d\s-]{8,}\d", out)


@given(st.from_regex(r"[a-z]{3,12}", fullmatch=True), st.from_regex(r"[a-z]{3,8}", fullmatch=True))
def test_a_vpa_local_part_keeps_two_characters(local: str, bank: str) -> None:
    assert redact(f"pay {local}@{bank}") == f"pay {local[:2]}**@{bank}"
