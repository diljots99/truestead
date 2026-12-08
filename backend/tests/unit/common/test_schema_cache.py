"""The OpenAPI schema is generated once per process (pfm/common/api/schema.py)."""

from __future__ import annotations

from typing import Any

import pytest
from drf_spectacular.generators import SchemaGenerator

from pfm.common.api import schema


@pytest.fixture(autouse=True)
def _fresh_cache() -> Any:
    schema.clear_schema_cache()
    yield
    schema.clear_schema_cache()


def test_the_schema_is_generated_once_and_served_every_time(
    client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    original = SchemaGenerator.get_schema

    def counted(self: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SchemaGenerator, "get_schema", counted)
    first = client.get("/api/v1/schema?format=json")
    second = client.get("/api/v1/schema?format=json")
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and first.json()["info"]["title"] == "Truestead API"
    assert len(calls) == 1
    assert 'filename="' in second["Content-Disposition"]


def test_each_language_has_its_own_copy(client: Any) -> None:
    client.get("/api/v1/schema?format=json")
    client.get("/api/v1/schema?format=json&lang=en")
    assert len(schema._generated) == 2
