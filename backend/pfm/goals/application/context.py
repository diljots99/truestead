"""Who is asking and what day it is: shared by every goals service."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass

from pfm.audit.application.services import AuditActor
from pfm.common.clock import household_today
from pfm.goals.domain.policy import Viewer
from pfm.identity.application.membership import Actor, current_tenant


@dataclass(frozen=True)
class Caller:
    person_id: uuid.UUID
    is_owner: bool
    audit: AuditActor

    @property
    def viewer(self) -> Viewer:
        return Viewer(self.person_id, self.is_owner)

    @property
    def actor_label(self) -> str:
        return str(self.audit.actor_id)


def caller_of(actor: Actor, audit: AuditActor) -> Caller:
    return Caller(actor.person_id, actor.is_owner, audit)


def today() -> dt.date:
    return household_today(current_tenant().time_zone)
