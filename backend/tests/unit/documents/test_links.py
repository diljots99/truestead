"""T047: link rules."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible
from pfm.documents.application import links, services, targets
from pfm.documents.infrastructure.models import Document, DocumentLink

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")
RECORD = uuid.uuid4()


class Fake:
    kind = "loan"

    def exists(self, target_id: uuid.UUID) -> bool:
        return target_id == RECORD

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {i: "Home loan" for i in target_ids}

    def visible_to(self, actor: Any, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        return set(target_ids) & {RECORD}


@pytest.fixture(autouse=True)
def registry() -> Iterator[None]:
    saved = dict(targets._registry)
    targets.reset({"loan": Fake()})
    yield
    targets.reset(saved)


def doc(household: Any) -> Document:
    return services.upload(b"%PDF-1.7\nlink", "a.pdf", AUDIT).document


def test_an_unknown_target_type_is_refused(household: Any) -> None:
    d = doc(household)
    with pytest.raises(targets.UnknownTarget):
        links.link(AUDIT, d.id, "spaceship", RECORD)


def test_a_missing_record_or_document_is_not_found(household: Any) -> None:
    d = doc(household)
    with pytest.raises(NotVisible):
        links.link(AUDIT, d.id, "loan", uuid.uuid4())
    with pytest.raises(NotVisible):
        links.link(AUDIT, uuid.uuid4(), "loan", RECORD)


def test_a_record_the_actor_cannot_see_is_not_found(household: Any) -> None:
    class Nobody:
        pass

    d = doc(household)
    targets.get("loan").visible_to = lambda actor, ids: set()  # type: ignore[method-assign]
    with pytest.raises(NotVisible):
        links.link(AUDIT, d.id, "loan", RECORD, actor=Nobody())  # type: ignore[arg-type]


def test_a_non_active_document_cannot_be_linked(household: Any) -> None:
    d = doc(household)
    Document.objects.filter(id=d.id).update(lifecycle="in_bin")
    with pytest.raises(links.NotLinkable):
        links.link(AUDIT, d.id, "loan", RECORD)


def test_one_record_at_two_locators_but_not_twice_at_one(household: Any) -> None:
    d = doc(household)
    a = links.link(AUDIT, d.id, "loan", RECORD, locator={"page": 1})
    b = links.link(AUDIT, d.id, "loan", RECORD, locator={"page": 2})
    again = links.link(AUDIT, d.id, "loan", RECORD, locator={"page": 1})
    assert a.created and b.created and not again.created and again.link.id == a.link.id
    plain = links.link(AUDIT, d.id, "loan", RECORD)
    assert plain.created and not links.link(AUDIT, d.id, "loan", RECORD).created
    assert DocumentLink.objects.count() == 3


def test_evidence_is_upgraded_but_never_downgraded(household: Any) -> None:
    d = doc(household)
    first = links.link(AUDIT, d.id, "loan", RECORD)
    upgraded = links.link(AUDIT, d.id, "loan", RECORD, is_evidence=True)
    assert upgraded.link.id == first.link.id and upgraded.link.is_evidence
    assert links.link(AUDIT, d.id, "loan", RECORD).link.is_evidence is True


@pytest.mark.parametrize(
    "locator",
    [
        {"colour": "red"},
        {"page": 0},
        {"row": "3"},
        {"page": True},
        {"reference": "x" * 201},
        {"reference": 5},
    ],
)
def test_bad_locators_are_refused(household: Any, locator: dict[str, Any]) -> None:
    d = doc(household)
    with pytest.raises(links.BadLocator):
        links.link(AUDIT, d.id, "loan", RECORD, locator=locator)


def test_locator_accepts_page_row_and_reference(household: Any) -> None:
    d = doc(household)
    ok = {"page": 2, "row": 5, "reference": "UTR 123"}
    assert links.link(AUDIT, d.id, "loan", RECORD, locator=ok).link.locator == ok


def test_unlinking_removes_one_link_only(household: Any) -> None:
    d = doc(household)
    a = links.link(AUDIT, d.id, "loan", RECORD, locator={"page": 1}).link
    links.link(AUDIT, d.id, "loan", RECORD, locator={"page": 2})
    links.unlink(AUDIT, a.id)
    assert [r["locator"] for r in links.links_for_document(d.id)] == [{"page": 2}]
    with pytest.raises(NotVisible):
        links.unlink(AUDIT, a.id)
    with pytest.raises(NotVisible):
        links.get_link(a.id)
    assert Document.objects.filter(id=d.id).exists()


def test_links_to_an_unregistered_kind_are_shown_without_a_name_and_prove_no_access(
    household: Any,
) -> None:
    from pfm.documents.application import access
    from pfm.documents.infrastructure.models import DocumentLink
    from pfm.identity.application.membership import Actor

    d = doc(household)
    DocumentLink.objects.create(
        document=d, target_type="statement", target_id=RECORD, created_by="1"
    )
    assert links.links_for_document(d.id)[0]["label"] == ""
    member = Actor(2, "member", uuid.uuid4())
    assert access.visible_ids(member, [d.id]) == set()
