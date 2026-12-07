"""The owner's data export for insurance (T113, Principle X).

Policy numbers and claim references leave masked (last four only): the encrypted columns and the
search index are never exported.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.db import models


def _value(value: Any) -> Any:
    return value if value is None or isinstance(value, bool | int | float | str) else str(value)


def export_data() -> dict[str, Any]:
    """Every insurance row for the current household, keyed by table name."""
    out: dict[str, Any] = {}
    for model in apps.get_app_config("insurance").get_models():
        fields = [f for f in model._meta.concrete_fields if not isinstance(f, models.BinaryField)]
        rows = model._default_manager.order_by("pk").values(*[f.attname for f in fields])
        out[model._meta.db_table] = [{k: _value(v) for k, v in row.items()} for row in rows]
    return out
