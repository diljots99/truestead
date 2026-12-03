from __future__ import annotations

import importlib.util
import pathlib

_PATH = (
    pathlib.Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/check_no_real_data.py"
)
_spec = importlib.util.spec_from_file_location("check_no_real_data", _PATH)
assert _spec is not None and _spec.loader is not None
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def test_the_shipped_fixtures_are_clean() -> None:
    assert check.scan([_PATH.parent]) == []
    assert check.main([str(_PATH.parent / "f03")]) == 0


def test_it_catches_real_looking_data(tmp_path: pathlib.Path) -> None:
    assert check.problems_in("acct 123456780123 x", "f")
    assert check.problems_in("PAN ABCDE1234F", "f")
    assert check.problems_in("mail me@gmail.com", "f")
    assert check.problems_in("ok me@bank.test, ZZZZZ0000Z, 123456789012, 2026101", "f") == []
    bad = tmp_path / "bad.txt"
    bad.write_text("9876543210123")
    assert check.main([str(bad)]) == 1
