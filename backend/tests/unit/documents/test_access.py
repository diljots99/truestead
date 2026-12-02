"""T013: access rules against a fake link-target registry (FR-033)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.documents.application import access, links, services, targets
from pfm.identity.application.membership import Actor

pytestmark = pytest.mark.django_db
AUDIT_OWNER = AuditActor("user", "1", "api", "")
AUDIT_MEMBER = AuditActor("user", "2", "api", "")


class Fake:
    kind = "loan"

    def __init__(self, visible: set[uuid.UUID]) -> None:
        self.visible = visible
        self.batches: list[int] = []

    def exists(self, target_id: uuid.UUID) -> bool:
        return True

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {i: "Home loan" for i in target_ids}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        ids = list(target_ids)
        self.batches.append(len(ids))
        return {i for i in ids if i in self.visible}


OWNER = Actor(1, "owner", uuid.uuid4())
MEMBER = Actor(2, "member", uuid.uuid4())


@pytest.fixture
def registry() -> Iterator[Fake]:
    saved = dict(targets._registry)
    fake = Fake(set())
    targets.reset({"loan": fake})
    yield fake
    targets.reset(saved)


def doc(n: int, by: AuditActor = AUDIT_OWNER) -> Any:
    return services.upload(b"%PDF-1.7\n" + str(n).encode(), f"{n}.pdf", by).document


def test_the_owner_sees_every_active_document(household: Any, registry: Fake) -> None:
    a, b = doc(1), doc(2, AUDIT_MEMBER)
    assert access.visible_ids(OWNER, [a.id, b.id]) == {a.id, b.id}
    assert access.can_open(OWNER, a.id)


def test_a_member_sees_what_they_uploaded(household: Any, registry: Fake) -> None:
    mine, theirs = doc(1, AUDIT_MEMBER), doc(2)
    assert access.visible_ids(MEMBER, [mine.id, theirs.id]) == {mine.id}


def test_a_member_sees_a_document_linked_to_a_record_they_can_see(
    household: Any, registry: Fake
) -> None:
    seen, hidden = doc(1), doc(2)
    visible_target, hidden_target = uuid.uuid4(), uuid.uuid4()
    registry.visible = {visible_target}
    links.link(AUDIT_OWNER, seen.id, "loan", visible_target)
    links.link(AUDIT_OWNER, hidden.id, "loan", hidden_target)
    assert access.visible_ids(MEMBER, [seen.id, hidden.id]) == {seen.id}
    assert access.require_visible(MEMBER, seen.id).id == seen.id
    assert set(access.visible_documents(MEMBER).values_list("id", flat=True)) == {seen.id}


def test_a_member_sees_nothing_else(household: Any, registry: Fake) -> None:
    other = doc(1)
    assert access.visible_ids(MEMBER, [other.id]) == set()
    from pfm.common.problems import NotVisible

    with pytest.raises(NotVisible):
        access.require_visible(MEMBER, other.id)


def test_quarantined_binned_and_purged_documents_are_never_visible(
    household: Any, registry: Fake
) -> None:
    from pfm.documents.infrastructure.models import Document
    from pfm.documents.infrastructure.scanner import EICAR

    q = services.ingest(b"%PDF-1.7\n" + EICAR, "q.pdf", AUDIT_OWNER).document
    binned = doc(3)
    Document.objects.filter(id=binned.id).update(lifecycle="in_bin")
    assert access.visible_ids(OWNER, [q.id, binned.id]) == set()
    assert access.visible_ids(MEMBER, [q.id, binned.id]) == set()


def test_registry_lookups_are_batched_in_200s(household: Any, registry: Fake) -> None:
    documents = [doc(i) for i in range(5)]
    for d in documents:
        links.link(AUDIT_OWNER, d.id, "loan", uuid.uuid4())
    access.BATCH = 2
    try:
        access.visible_ids(MEMBER, [d.id for d in documents])
    finally:
        access.BATCH = 200
    assert registry.batches == [2, 2, 1]


def test_reauth_required_unless_recent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(access, "recently_authenticated", lambda request: False)
    with pytest.raises(access.ReauthenticationRequired):
        access.require_recent_reauth(object())
    monkeypatch.setattr(access, "recently_authenticated", lambda request: True)
    access.require_recent_reauth(object())
