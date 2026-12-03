from __future__ import annotations

import uuid

from pfm.categorisation.infrastructure.models import CategorisationRule


def rules_using(category_id: uuid.UUID) -> list[str]:
    names = CategorisationRule.objects.filter(
        category_id=category_id, enabled=True, deleted_at__isnull=True
    ).values_list("name", flat=True)
    return [f"rule {name}" for name in names]
