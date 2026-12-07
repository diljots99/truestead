"""T087 (FR-018, R15): optimizer analyses and plans are outside any AI-assistant context unless
the owner opts in, and nothing else can reach them."""

from __future__ import annotations

import pathlib
import re

from django.apps import apps

from pfm.optimizer import ai_context

PFM = pathlib.Path(__file__).resolve().parents[3] / "pfm"
NETWORK = re.compile(
    r"^\s*(import|from)\s+(requests|httpx|urllib3?|socket|aiohttp|smtplib)\b", re.M
)


def test_excluded_by_default_and_every_table_is_listed() -> None:
    assert ai_context.DEFAULT == "excluded"
    tables = {m._meta.db_table for m in apps.get_app_config("optimizer").get_models()}
    assert tables == set(ai_context.EXCLUDED_TABLES)


def test_no_other_module_reads_the_optimizer() -> None:
    offenders = [
        str(path.relative_to(PFM))
        for path in PFM.rglob("*.py")
        if "optimizer" not in path.relative_to(PFM).parts[:1]
        and re.search(r"^\s*(from|import)\s+pfm\.optimizer", path.read_text("utf-8"), re.M)
        and path.relative_to(PFM).parts[0] != "optimizer"
        and path.name not in ("urls.py", "settings.py")
    ]
    assert offenders == []


def test_the_optimizer_makes_no_outbound_calls() -> None:
    offenders = [
        str(path.relative_to(PFM))
        for path in (PFM / "optimizer").rglob("*.py")
        if NETWORK.search(path.read_text("utf-8"))
    ]
    assert offenders == []
