"""Column mappings for spreadsheets nobody has a reader for (FR-007, FR-008, US6).

A mapping is saved as a reader (kind `mapping`) tied to the layout's header row, so the next file
with the same columns is read with no questions. Sheets rarely show the statement's own balances:
the owner then declares them, and the gate checks the lines against what was declared.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible, Problem
from pfm.documents.application import layout as vault_layout
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import layouts, readers
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.domain import reader_schema
from pfm.ingestion.infrastructure.models import Import, Reader, ReaderVersion

STYLES = {
    "separate_debit_credit": "separate_columns",
    "signed_amount": "minus",
    "amount_with_drcr": "drcr_suffix",
}
ROLES = ("date", "description", "debit", "credit", "amount", "balance", "reference")


def signature(header_cells: list[str]) -> str:
    norm = "|".join(" ".join(c.lower().split()) for c in header_cells if c.strip())
    return hashlib.sha256(norm.encode()).hexdigest()


def _sheet(imp: Import, header_row: int = 1) -> tuple[Any, list[str]]:
    layout = layouts.to_layout(vault_layout.layout(documents.get_document(imp.document_id)))
    if layout.kind != "sheet":
        raise Problem("Column mapping is for spreadsheets only.")
    header = next((ln for ln in layout.lines if ln.row == header_row), None)
    return layout, list(header.cells) if header else []


def preview(imp: Import, header_row: int = 1) -> dict[str, Any]:
    layout, header = _sheet(imp, header_row)
    sig = signature(header)
    saved = Reader.objects.filter(kind="mapping", layout_signature=sig, status="active").first()
    return {
        "header_row": header,
        "rows": [list(ln.cells) for ln in layout.lines if ln.row and ln.row > header_row][:10],
        "layout_signature": sig,
        "saved_mapping": _mapping_of(saved) if saved else None,
    }


def _mapping_of(reader: Reader) -> dict[str, Any]:
    version = ReaderVersion.objects.get(reader=reader, version=reader.current_version)
    sheet = version.definition["table"]["sheet"]
    return {
        "name": reader.name,
        "header_row": sheet.get("header_row", 1),
        "columns": sheet["headers"],
        "date_format": version.definition["conventions"]["date_formats"][0],
        "amount_style": {v: k for k, v in STYLES.items()}[
            version.definition["conventions"]["amount"]["negative"]
        ],
    }


def definition_for(mapping: dict[str, Any], key: str, header: list[str]) -> dict[str, Any]:
    columns = {k: v for k, v in mapping["columns"].items() if k in ROLES and v}
    if "date" not in columns or "description" not in columns:
        raise Problem("Map at least the date and the description columns.")
    style = mapping["amount_style"]
    if style not in STYLES:
        raise Problem("Choose how amounts are shown.")
    if style == "separate_debit_credit" and not ("debit" in columns and "credit" in columns):
        raise Problem("Map both the debit and the credit columns.")
    if style != "separate_debit_credit" and "amount" not in columns:
        raise Problem("Map the amount column.")
    for name in columns.values():
        if name not in header:
            raise Problem(f"There is no column called “{name}” in this file.")
    markers = [
        {"pattern": "(?i)" + re.escape(name), "weight": 10, "region": "sheet_header"}
        for name in dict.fromkeys(columns.values())
    ]
    return {
        "schema_version": 1,
        "key": key,
        "name": mapping.get("name") or "Spreadsheet",
        "institution_code": None,
        "statement_type": "bank_account",
        "input": "sheet",
        "detect": {"min_score": 10 * len(markers), "markers": markers},
        "fields": {},
        "table": {
            "mode": "sheet_columns",
            "sheet": {"header_row": int(mapping.get("header_row", 1)), "headers": columns},
        },
        "conventions": {
            "date_formats": [mapping["date_format"]],
            "amount": {"thousands": ",", "decimal": ".", "negative": STYLES[style]},
        },
    }


@transaction.atomic
def save_mapping(
    import_id: uuid.UUID, mapping: dict[str, Any], actor: Actor, audit: AuditActor
) -> Import:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to map columns.")
    imp: Import | None = Import.objects.select_for_update().filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such import.")
    if imp.state in ("posting", "posted", "undone"):
        raise Problem("This import is posted. Undo it first.")
    header_row = int(mapping.get("header_row", 1))
    _layout, header = _sheet(imp, header_row)
    sig = signature(header)
    key = f"mapping.{sig[:16]}"
    definition = definition_for(mapping, key, header)
    try:
        reader_schema.validate(definition)
    except reader_schema.ReaderInvalid as exc:
        raise Problem("; ".join(exc.problems[:3])) from exc
    reader = Reader.objects.filter(key=key).first()
    sha = reader_schema.definition_sha256(definition)
    if reader is None:
        reader = Reader.objects.create(
            key=key,
            name=definition["name"],
            kind="mapping",
            statement_type="bank_account",
            account_id=imp.account_id,
            layout_signature=sig,
            created_by=audit.actor_id,
        )
        version = 1
    else:
        version = reader.current_version + 1
        reader.current_version, reader.status = version, "active"
        reader.save(update_fields=["current_version", "status"])
    ReaderVersion.objects.create(
        reader=reader,
        version=version,
        definition=definition,
        definition_sha256=sha,
        schema_version=1,
        submitted_by=audit.actor_id,
        samples_passed=1,
        note="column mapping",
        created_by=audit.actor_id,
    )
    declared = {}
    for name in ("declared_opening", "declared_closing"):
        if mapping.get(name):
            declared[name] = str(mapping[name]["amount"])
    imp.source_ref = {**(imp.source_ref or {}), "declared": declared, "input": "sheet"}
    imp.save(update_fields=["source_ref"])
    record_audit(audit, "mapping_save", "ingestion_reader", reader.id, after={"key": key})
    imp = Import.objects.get(id=imp.id)
    from pfm.ingestion.application import posting

    posting.rerun(imp.id, audit)
    return cast(Import, Import.objects.get(id=imp.id))


def apply_sheet_facts(imp: Import, extraction: Any) -> None:
    """Fill what a sheet cannot say itself: its period from the lines; balances from the file's own
    running balance or from what the owner declared."""
    fields = extraction.fields
    dates = [r.date for r in extraction.lines if r.date]
    if dates:
        fields.setdefault("period_start", None)
        fields["period_start"] = fields.get("period_start") or min(dates)
        fields["period_end"] = fields.get("period_end") or max(dates)
    declared = (imp.source_ref or {}).get("declared", {})
    try:
        if declared.get("declared_opening") is not None:
            fields["opening_balance"] = Decimal(declared["declared_opening"])
        if declared.get("declared_closing") is not None:
            fields["closing_balance"] = Decimal(declared["declared_closing"])
    except InvalidOperation:  # pragma: no cover  (declared values come from validated input)
        pass
    rows = extraction.lines
    if (
        fields.get("opening_balance") is None
        and rows
        and rows[0].balance is not None
        and rows[0].amount is not None
        and rows[0].direction
    ):
        sign = 1 if rows[0].direction == "credit" else -1
        fields["opening_balance"] = rows[0].balance - sign * rows[0].amount
    if fields.get("closing_balance") is None and rows and rows[-1].balance is not None:
        fields["closing_balance"] = rows[-1].balance


def declared(imp: Import) -> bool:
    return bool((imp.source_ref or {}).get("declared"))


def reader_account(reader: readers.ReaderDef) -> uuid.UUID | None:
    if reader.kind != "mapping":
        return None
    row = Reader.objects.filter(key=reader.key).first()
    return row.account_id if row else None
