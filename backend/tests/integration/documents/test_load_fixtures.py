"""T039: the fixture loader stores the samples and a deterministic corpus."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.documents.infrastructure.management.commands import load_f09_fixtures as loader
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db


def test_sample_stores_each_fixture_format(household: Any, f09: dict[str, bytes]) -> None:
    call_command("load_f09_fixtures", "--sample", "--household", str(household["tenant"].id))
    stored = Document.objects.filter(source="fixture")
    assert stored.count() >= 15
    assert "application/pdf" in set(stored.values_list("media_type", flat=True))


def test_the_corpus_is_deterministic_and_has_a_known_item_per_document(household: Any) -> None:
    languages = set()
    for i in range(10):
        lang, name, data = loader.corpus_document(i)
        assert loader.corpus_document(i) == (lang, name, data)
        assert loader.known_item(lang, i) in data.decode("utf-8")
        languages.add(lang)
    assert languages == set(loader.VOCAB)
    call_command("load_f09_fixtures", "--corpus", "10")
    assert Document.objects.filter(source="fixture").count() == 10


def test_arguments_are_checked(household: Any) -> None:
    with pytest.raises(CommandError, match="--sample"):
        call_command("load_f09_fixtures")
    with pytest.raises(CommandError, match="No such household"):
        call_command("load_f09_fixtures", "--sample", "--household", "nope")
