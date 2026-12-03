from __future__ import annotations

import pytest

from pfm.common import registry
from pfm.common.networth_contract import CoverageDeclaration


class Fake:
    module = "fake"

    def positions(self, *a: object) -> dict:  # type: ignore[type-arg]
        return {}

    def changed_since(self, *a: object) -> list:  # type: ignore[type-arg]
        return []

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration("fake", frozenset())


@pytest.mark.usefixtures("empty_registry")
def test_register_and_list() -> None:
    registry.register_contributor(Fake())
    assert [c.module for c in registry.contributors()] == ["fake"]


@pytest.mark.usefixtures("empty_registry")
def test_duplicate_is_refused() -> None:
    registry.register_contributor(Fake())
    with pytest.raises(registry.RegistryError):
        registry.register_contributor(Fake())


@pytest.mark.usefixtures("empty_registry")
def test_absent_source_returns_none_and_unknown_name_refused() -> None:
    assert registry.source("payroll") is None
    registry.register_source("payroll", object())
    assert registry.source("payroll") is not None
    with pytest.raises(registry.RegistryError):
        registry.register_source("payroll", object())
    with pytest.raises(registry.RegistryError):
        registry.register_source("nope", object())
