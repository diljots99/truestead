"""Column types from data-model.md: money (19,4), quantity (30,18), price (24,8), pct (9,6)."""

from __future__ import annotations

from typing import Any

from django.db import models


def money(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=19, decimal_places=4, **options)


def quantity(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=30, decimal_places=18, **options)


def price(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=24, decimal_places=8, **options)


def rate(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=20, decimal_places=10, **options)


def pct(**options: Any) -> models.DecimalField[Any, Any]:
    return models.DecimalField(max_digits=9, decimal_places=6, **options)
