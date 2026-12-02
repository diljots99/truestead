"""T048: link and unlink are audited; both directions return labelled links."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import links, services, targets

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")
RECORD = uuid.uuid4()


class Fake:
    kind = "loan"

    def exists(self, target_id: uuid.UUID) -> bool:
        return True

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {i: "Home loan" for i in target_ids}

    def visible_to(self, actor: Any, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        return set(target_ids)


@pytest.fixture(autouse=True)
def registry() -> Iterator[None]:
    saved = dict(targets._registry)
    targets.reset({"loan": Fake()})
    yield
    targets.reset(saved)


def test_link_and_unlink_are_audited_and_both_directions_work(household: Any) -> None:
    d1 = services.upload(b"%PDF-1.7\none", "one.pdf", AUDIT).document
    d2 = services.upload(b"%PDF-1.7\ntwo", "two.pdf", AUDIT).document
    a = links.link(AUDIT, d1.id, "loan", RECORD, locator={"page": 3}, is_evidence=True).link
    links.link(AUDIT, d2.id, "loan", RECORD)
    forward = links.links_for_document(d1.id)
    assert forward[0]["label"] == "Home loan" and forward[0]["locator"] == {"page": 3}
    backward = links.for_target("loan", RECORD)
    assert {r["document_id"] for r in backward} == {str(d1.id), str(d2.id)}
    assert all(r["marker"] is None and r["state"] == "active" for r in backward)
    links.unlink(AUDIT, a.id)
    assert [r["document_id"] for r in links.for_target("loan", RECORD)] == [str(d2.id)]
    actions = list(
        AuditRecord.objects.filter(action__in=["link", "unlink"]).values_list("action", flat=True)
    )
    assert actions.count("link") == 2 and actions.count("unlink") == 1
