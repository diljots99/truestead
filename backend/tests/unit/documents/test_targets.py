"""T012: the link-target registry."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator

import pytest

from pfm.documents.application import targets


class FakeTarget:
    def __init__(self, kind: str, existing: set[uuid.UUID]) -> None:
        self.kind = kind
        self.existing = existing
        self.calls: list[list[uuid.UUID]] = []

    def exists(self, target_id: uuid.UUID) -> bool:
        return target_id in self.existing

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        ids = list(target_ids)
        self.calls.append(ids)
        return {i: f"Record {str(i)[:4]}" for i in ids if i in self.existing}

    def visible_to(self, actor: object, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        return {i for i in target_ids if i in self.existing}


@pytest.fixture(autouse=True)
def clean_registry() -> Iterator[None]:
    saved = dict(targets._registry)
    targets.reset()
    yield
    targets.reset(saved)


def test_register_and_get() -> None:
    fake = FakeTarget("loan", set())
    targets.register(fake)
    assert targets.get("loan") is fake
    assert targets.kinds() == ["loan"]


def test_an_unregistered_type_is_refused() -> None:
    with pytest.raises(targets.UnknownTarget):
        targets.get("nothing")


def test_a_duplicate_registration_is_refused() -> None:
    targets.register(FakeTarget("loan", set()))
    with pytest.raises(ValueError, match="already registered"):
        targets.register(FakeTarget("loan", set()))


def test_exists_labels_and_visible_to_take_batches() -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    fake = FakeTarget("loan", {a, b})
    targets.register(fake)
    target = targets.get("loan")
    assert target.exists(a) and not target.exists(c)
    assert set(target.labels([a, b, c])) == {a, b}
    assert fake.calls == [[a, b, c]]  # one call for the whole batch
    assert target.visible_to(object(), [a, c]) == {a}  # type: ignore[arg-type]


def test_reset_can_replace_the_registry() -> None:
    fake = FakeTarget("loan", set())
    targets.reset({"loan": fake})
    assert targets.get("loan") is fake
