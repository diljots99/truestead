"""T066 (scaled): known-item search in all five languages on a generated corpus.

The task asks for 10,000 documents; this runs 150 so the suite stays fast. Set
F09_CORPUS_SIZE=10000 to run the full size (SC-004).
"""

from __future__ import annotations

import os
import time
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.documents.application import extraction, search, services
from pfm.documents.infrastructure.management.commands import load_f09_fixtures as loader
from pfm.identity.application.membership import actor_for

pytestmark = pytest.mark.django_db
SIZE = int(os.environ.get("F09_CORPUS_SIZE", "150"))
AUDIT = AuditActor("system", "system", "system", "")


def test_known_item_is_in_the_top_5_for_every_language_and_fast(household: Any) -> None:
    stored = {}
    for i in range(SIZE):
        lang, name, data = loader.corpus_document(i)
        document = services.upload(data, name, AUDIT).document
        extraction.extract(document.id)
        stored[i] = (lang, document.id)
    actor = actor_for(household["owner"].pk)
    hits = dict.fromkeys(loader.VOCAB, 0)
    totals = dict.fromkeys(loader.VOCAB, 0)
    slowest = 0.0
    for i in range(0, SIZE, max(1, SIZE // 100)):
        lang, document_id = stored[i]
        started = time.perf_counter()
        page = search.list_documents(actor, search.Filters(q=loader.known_item(lang, i)), limit=5)
        slowest = max(slowest, time.perf_counter() - started)
        totals[lang] += 1
        hits[lang] += str(document_id) in [r["id"] for r in page.results]
    for lang in loader.VOCAB:
        assert totals[lang] and hits[lang] / totals[lang] >= 0.9, lang
    assert slowest < 2.0
