"""The blind-token search vector (research R13).

Each folded word becomes a keyed hash before it reaches the database; the `tsvector` is written as
a literal of hashes with positions and weight classes (A: type, issuer, tags, file name; B: notes;
D: body). No readable word is stored. Matching is whole-word only.
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from django.db import connection

from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import keys
from pfm.documents.domain.tokenise import INDEX_VERSION, tokenise
from pfm.documents.infrastructure.models import Document, DocumentDetail

MAX_POSITION = 16000
PAGE_BREAK = "\f"


def blind(tenant_id: uuid.UUID, word: str) -> str:
    return keys.blind_token(tenant_id, word)


def build_literal(tenant_id: uuid.UUID, fields: list[tuple[str, str]], body: str) -> str:
    """A tsvector literal from (weight, text) fields plus the body (weight D)."""
    positions: dict[str, list[str]] = defaultdict(list)
    cursor = 0
    for weight, text in [*fields, ("D", body)]:
        for token in tokenise(text):
            cursor += 1
            if cursor > MAX_POSITION:
                break
            positions[blind(tenant_id, token.text)].append(f"{cursor}{weight}")
        cursor += 1  # a gap, so a phrase never spans two fields
    return " ".join(f"'{h}':{','.join(p)}" for h, p in sorted(positions.items()))


def detail_fields(document: Document, detail: DocumentDetail) -> list[tuple[str, str]]:
    names = " ".join(document.filenames.values_list("filename", flat=True))
    a = " ".join([detail.doc_type or "", detail.issuer_name or "", " ".join(detail.tags), names])
    return [("A", a), ("B", detail.notes or "")]


def write_vector(document: Document, detail: DocumentDetail, body: str) -> None:
    tenant_id = current_tenant_id()
    literal = build_literal(tenant_id, detail_fields(document, detail), body)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO document_search (document_id, tenant_id, vector, index_version) "
            "VALUES (%s, %s, %s::tsvector, %s) ON CONFLICT (document_id) DO UPDATE "
            "SET vector = EXCLUDED.vector, index_version = EXCLUDED.index_version",
            [document.id, tenant_id, literal, INDEX_VERSION],
        )
