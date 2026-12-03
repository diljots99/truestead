from __future__ import annotations

import uuid

import pytest

from pfm.networth.domain import scope

ME, OTHER = uuid.uuid4(), uuid.uuid4()


def test_owner_defaults_to_household_and_may_pick_a_person() -> None:
    assert scope.resolve(None, None, is_owner=True, actor_person=ME) == (
        scope.Scope(None),
        "responsibility",
    )
    got, basis = scope.resolve(
        str(OTHER), "legal", is_owner=True, actor_person=ME, household_people=frozenset({OTHER})
    )
    assert got.person == OTHER and basis == "legal" and got.key == f"person:{OTHER}"
    assert scope.Scope(None).key == "household"
    assert scope.resolve("household", None, is_owner=True, actor_person=ME)[0].person is None


def test_owner_cannot_pick_a_stranger_or_garbage() -> None:
    with pytest.raises(scope.ScopeError):
        scope.resolve(
            str(OTHER), None, is_owner=True, actor_person=ME, household_people=frozenset({ME})
        )
    with pytest.raises(scope.ScopeError):
        scope.resolve("nonsense", None, is_owner=True, actor_person=ME)
    with pytest.raises(scope.ScopeError):
        scope.resolve(None, "weird", is_owner=True, actor_person=ME)


def test_member_is_forced_to_themselves() -> None:
    assert scope.resolve(None, None, is_owner=False, actor_person=ME)[0].person == ME
    assert scope.resolve(str(ME), None, is_owner=False, actor_person=ME)[0].person == ME
    for asked in ("household", str(OTHER)):
        with pytest.raises(scope.NotVisibleScope) as caught:
            scope.resolve(asked, None, is_owner=False, actor_person=ME)
        assert caught.value.status == 403 and caught.value.code == "not_visible"
