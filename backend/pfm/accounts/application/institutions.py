"""Institution lookup: the shared list plus the household's own additions (FR-002, research R14)."""

from __future__ import annotations

from dataclasses import dataclass

from pfm.accounts.infrastructure import repositories


@dataclass(frozen=True)
class InstitutionView:
    code: str | None
    custom_institution_id: str | None
    name: str
    short_name: str | None
    kind: str


def search(query: str | None = None, kind: str | None = None) -> list[InstitutionView]:
    """Shared institutions first (by name), then the household's custom ones."""
    shared = [
        InstitutionView(i.code, None, i.name, i.short_name, i.kind)
        for i in repositories.search_institutions(query, kind)
    ]
    custom = [
        InstitutionView(None, str(c.id), c.name, None, "custom")
        for c in repositories.search_custom_institutions(query, kind)
    ]
    shared.sort(key=lambda row: row.name.casefold())  # the database's collation varies
    custom.sort(key=lambda row: row.name.casefold())
    return shared + custom
