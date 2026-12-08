"""The instrument-master loader: schemes from a saved AMFI file, only once."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.investments.infrastructure.models import Instrument

pytestmark = pytest.mark.django_db

FILE = """Scheme Code;ISIN 1;ISIN 2;Scheme Name;Plan;Option;Net Asset Value;Date
Sample Mutual Fund
200001;INF000A00002;-;Sample Tax Saver Fund;Direct Plan;Growth Option;45.5000;08-Dec-2026
200002;INF000A00003;-;Sample Other Fund;Direct Plan;Growth Option;12.2500;08-Dec-2026
"""


def test_schemes_are_added_once(tmp_path: Path) -> None:
    saved = tmp_path / "nav.txt"
    saved.write_text(FILE, encoding="utf-8")
    call_command("load_instruments", str(saved), codes="200001, 200009")
    found = Instrument.objects.get(identifier="200001")
    assert found.kind == "mf_scheme" and found.identifier_type == "amfi_code"
    assert found.name == "Sample Tax Saver Fund - Direct Plan - Growth Option"
    assert not Instrument.objects.filter(identifier="200002").exists()  # not asked for
    call_command("load_instruments", str(saved))  # all of them; the first is already known
    assert Instrument.objects.filter(identifier_type="amfi_code").count() == 2


def test_a_missing_file_or_an_empty_result_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CommandError):
        call_command("load_instruments", str(tmp_path / "none.txt"))
    saved = tmp_path / "nav.txt"
    saved.write_text(FILE, encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("load_instruments", str(saved), codes="999999")
