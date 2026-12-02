"""Where extraction and rendering ask for a locked file's password (completed by US5).

Until passwords exist this returns nothing, so a locked document stays `locked`.
"""

from __future__ import annotations

from pfm.documents.infrastructure.models import Document


def password_for(document: Document) -> str | None:
    return None
