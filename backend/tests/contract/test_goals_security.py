"""T106: no secrets cross the goals API and nothing deletes a goal, source or outcome."""

from __future__ import annotations

import re

from drf_spectacular.generators import SchemaGenerator

SECRET = re.compile(r"password|passcode|\bpin\b|cvv|\botp\b|card_number|pan\b", re.IGNORECASE)


def goals_operations() -> dict[tuple[str, str], object]:
    live = SchemaGenerator().get_schema(request=None, public=True)
    return {
        (path, method): op
        for path, item in live["paths"].items()
        if "/goals" in path or "earmark-summary" in path
        for method, op in item.items()
        if method in {"get", "post", "put", "patch", "delete"}
    }


def test_no_goals_endpoint_deletes_anything() -> None:
    ops = goals_operations()
    assert ops
    assert not [key for key in ops if key[1] == "delete"]


def test_no_secret_fields_in_goals_schema() -> None:
    live = SchemaGenerator().get_schema(request=None, public=True)
    text = " ".join(
        str(op) for (path, _), op in goals_operations().items() if SECRET.search(path) is None
    )
    assert not SECRET.search(text)
    assert all(not SECRET.search(p) for p in live["paths"] if "/goals" in p)
