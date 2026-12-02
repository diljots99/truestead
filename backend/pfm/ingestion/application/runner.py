"""One background run of an import: read, evaluate, and post by itself when the rules allow."""

from __future__ import annotations

import uuid

from pfm.audit.application.services import SYSTEM
from pfm.identity.application.membership import owner_actor
from pfm.ingestion.application import pipeline, posting
from pfm.ingestion.infrastructure.models import Import


def process(import_id: uuid.UUID) -> Import:
    imp = pipeline.read_import(import_id, SYSTEM)
    if imp.state == "ready":
        actor = owner_actor()
        if actor is not None:
            imp = posting.auto_post(import_id, actor)
    return imp
