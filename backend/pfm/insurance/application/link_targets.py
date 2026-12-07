"""Policies as document link targets, so schedules, notices and statements attach to a policy."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.documents.application import targets
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access
from pfm.insurance.infrastructure.models import Policy


class PolicyTarget:
    kind = "insurance_policy"

    def exists(self, target_id: uuid.UUID) -> bool:
        return Policy.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = Policy.objects.filter(id__in=list(target_ids))
        return {p.id: f"{p.insurer_name} {p.policy_type.replace('_', ' ')}" for p in rows}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        wanted = set(target_ids)
        return {
            pid
            for pid, vis in access.visibility_map(actor).items()
            if pid in wanted and vis.can("documents")
        }


def register_all() -> None:
    if PolicyTarget.kind not in targets.kinds():
        targets.register(PolicyTarget())
