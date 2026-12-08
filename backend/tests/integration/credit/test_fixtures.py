"""The synthetic report generator writes files the built-in reader and the check understand."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.core.management import call_command

from pfm.credit.domain.reading_check import reading_check
from pfm.credit.domain.schema import ReadFailure, ReadResult
from pfm.credit.infrastructure import readers
from pfm.credit.infrastructure.management.commands import load_f20_fixtures as cmd

pytestmark = pytest.mark.django_db


def test_generated_reports_read_and_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cmd, "OUT", tmp_path)
    call_command("load_f20_fixtures")
    for bureau in ("cibil", "experian", "equifax", "crif"):
        result = readers.parse_report((tmp_path / f"{bureau}.txt").read_text(encoding="utf-8"))
        assert isinstance(result, ReadResult) and result.bureau == bureau
        assert reading_check(result).passed
    nos = readers.parse_report((tmp_path / "no-score.txt").read_text(encoding="utf-8"))
    assert isinstance(nos, ReadResult) and nos.score is None
    bad = readers.parse_report((tmp_path / "count-mismatch.txt").read_text(encoding="utf-8"))
    assert isinstance(bad, ReadResult) and not reading_check(bad).passed
    odd = readers.parse_report((tmp_path / "changed-layout.txt").read_text(encoding="utf-8"))
    assert isinstance(odd, ReadFailure)
