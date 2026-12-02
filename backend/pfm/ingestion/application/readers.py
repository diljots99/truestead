"""Reader selection: built-in, household and mapping readers, scored by their detect markers.

Selection is deterministic: the highest score at or above `min_score` wins; a tie goes to the
household's own reader, then the highest version, then the key (R4). The reader and its version
are recorded on the import, so an old import is always explained by the reader that read it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from pfm.ingestion.domain import engine
from pfm.ingestion.domain.layout import Layout
from pfm.ingestion.infrastructure.models import Reader, ReaderVersion
from pfm.ingestion.infrastructure.reference import loader

_extra_builtins: list[loader.BuiltinReader] = []


@dataclass(frozen=True)
class ReaderDef:
    key: str
    version: int
    kind: str  # builtin | household | mapping
    definition: dict[str, Any]
    reader_id: uuid.UUID | None = None


def register_builtin(definition: dict[str, Any], version: int = 1) -> None:
    """Add a built-in reader from another module (tax, credit, assets); validated first."""
    from pfm.ingestion.domain import reader_schema

    reader_schema.validate(definition, builtin=True)
    _extra_builtins[:] = [r for r in _extra_builtins if r.key != definition["key"]]
    _extra_builtins.append(
        loader.BuiltinReader(
            definition["key"],
            version,
            "extra",
            definition.get("institution_code"),
            definition["statement_type"],
            definition["input"],
            definition,
        )
    )


def builtins() -> list[ReaderDef]:
    return [
        ReaderDef(r.key, r.version, "builtin", r.definition)
        for r in (*loader.load_all(), *_extra_builtins)
    ]


def builtin_by_key(key: str) -> ReaderDef | None:
    return next((r for r in builtins() if r.key == key), None)


def household(input_kind: str | None = None) -> list[ReaderDef]:
    out = []
    for reader in Reader.objects.filter(status__in=["active", "needs_fix"]):
        version = ReaderVersion.objects.get(reader=reader, version=reader.current_version)
        if input_kind and version.definition.get("input") != input_kind:
            continue
        out.append(
            ReaderDef(
                reader.key, reader.current_version, reader.kind, version.definition, reader.id
            )
        )
    return out


def definition_of(key: str, version: int | None = None) -> ReaderDef | None:
    reader = Reader.objects.filter(key=key).first()
    if reader is not None:
        wanted = version or reader.current_version
        row = ReaderVersion.objects.filter(reader=reader, version=wanted).first()
        if row is not None:
            return ReaderDef(reader.key, row.version, reader.kind, row.definition, reader.id)
    return builtin_by_key(key)


_PRIORITY = {"mapping": 0, "household": 1, "builtin": 2}


def select(layout: Layout, input_kind: str, document_kind: str | None = None) -> ReaderDef | None:
    """The best reader for this layout, or None when nothing reaches its minimum score."""
    scored: list[tuple[int, int, int, str, ReaderDef]] = []
    for reader in [*household(input_kind), *builtins()]:
        d = reader.definition
        if d["input"] != input_kind or d["statement_type"] == "alert":
            continue
        own_kind = d.get("document_kind") if d["statement_type"] == "document" else None
        if own_kind != document_kind:
            continue  # a kind reads with its own readers; statements never use them
        score = engine.detect_score(d, layout)
        if score >= int(d["detect"]["min_score"]):
            scored.append((-score, _PRIORITY[reader.kind], -reader.version, reader.key, reader))
    if not scored:
        return None
    scored.sort(key=lambda t: t[:4])
    return scored[0][4]


# ------------------------------------------------------------------ household readers (US8)

from decimal import Decimal  # noqa: E402

from django.db import transaction  # noqa: E402

from pfm.audit.application.services import AuditActor, record_audit  # noqa: E402
from pfm.common.problems import Conflict, NotVisible, Problem  # noqa: E402
from pfm.documents.application import layout as vault_layout  # noqa: E402
from pfm.documents.application import services as documents  # noqa: E402
from pfm.ingestion.application import layouts  # noqa: E402
from pfm.ingestion.domain import duplicates, gate, reader_schema  # noqa: E402


class ReaderRejected(Problem):
    status = 422
    code = "reader_rejected"
    title = "The reader was not saved"


@dataclass(frozen=True)
class SampleResult:
    import_id: uuid.UUID
    passed: bool
    deterministic: bool
    line_count: int
    gate: dict[str, Any]
    first_failure: str | None
    summary: dict[str, Any]


def summary_of(definition: dict[str, Any], extraction: engine.Extraction) -> dict[str, Any]:
    lines = [
        duplicates.SigLine(
            r.date, r.amount or Decimal(0), r.direction or "debit", r.narration, r.balance
        )
        for r in extraction.lines
    ]
    f = extraction.fields
    return {
        "opening": _d(f.get("opening_balance", f.get("previous_balance"))),
        "closing": _d(f.get("closing_balance", f.get("total_amount_due"))),
        "line_count": len(lines),
        "content_signature": duplicates.content_signature(duplicates.line_signatures(lines)),
    }


def _d(value: Any) -> str | None:
    return None if value is None else f"{value:f}"


def _gate_of(definition: dict[str, Any], extraction: engine.Extraction) -> gate.GateResult:
    f = extraction.fields
    if extraction.problems:
        return gate.GateResult("fail", reason="Some lines could not be read exactly.")
    owed = definition["statement_type"] == "credit_card"
    return gate.run(
        statement_type=definition["statement_type"],
        opening=f.get("opening_balance"),
        closing=f.get("closing_balance"),
        previous=f.get("previous_balance"),
        total_due=f.get("total_amount_due"),
        lines=[
            gate.GateLine(r.ordinal, r.date, r.amount, r.direction, None if owed else r.balance)
            for r in extraction.lines
            if r.amount is not None and r.direction is not None
        ],
    )


def check_sample(definition: dict[str, Any], import_id: uuid.UUID) -> SampleResult:
    """Read one sample twice with the real engine and run the gate (FR-009d)."""
    from pfm.ingestion.infrastructure.models import Import

    imp = Import.objects.filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such sample statement.")
    layout = layouts.to_layout(vault_layout.layout(documents.get_document(imp.document_id)))
    if not engine.detects(definition, layout):
        return SampleResult(
            import_id,
            False,
            True,
            0,
            {"status": "fail"},
            "The detection markers do not match this statement.",
            {},
        )
    first = engine.run(definition, layout)
    second = engine.run(definition, layout)
    deterministic = first == second
    result = _gate_of(definition, first)
    summary = summary_of(definition, first)
    failure = None
    if not result.passed:
        failure = result.reason or "The gate failed."
        if result.break_ordinal:
            failure += f" It breaks at line {result.break_ordinal}."
    elif not deterministic:
        failure = "Reading twice gave different results."
    return SampleResult(
        import_id,
        result.passed and deterministic,
        deterministic,
        len(first.lines),
        {
            "status": "pass" if result.passed else "fail",
            "check": result.check,
            "break_ordinal": result.break_ordinal,
            "expected": _d(result.expected),
            "found": _d(result.found),
        },
        failure,
        summary,
    )


def validate(
    definition: dict[str, Any],
    sample_import_ids: list[uuid.UUID],
    reader_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Dry run: schema, then every sample twice with the gate. Saves nothing."""
    try:
        reader_schema.validate(definition)
    except reader_schema.ReaderInvalid as exc:
        return {"saved": False, "schema_errors": exc.problems, "results": []}
    results = [check_sample(definition, i) for i in sample_import_ids]
    held = _existing_samples(reader_id, definition)
    return {
        "saved": False,
        "schema_errors": [],
        "results": [_result_json(r) for r in [*results, *held]],
    }


def _result_json(r: SampleResult) -> dict[str, Any]:
    return {
        "import_id": str(r.import_id),
        "passed": r.passed,
        "deterministic": r.deterministic,
        "gate": r.gate,
        "line_count": r.line_count,
        "first_failure": r.first_failure,
    }


def _existing_samples(
    reader_id: uuid.UUID | None, definition: dict[str, Any]
) -> list[SampleResult]:
    """Samples already attached to the reader: a fix must not break what worked (FR-009d)."""
    from pfm.ingestion.infrastructure.models import ReaderSample

    if reader_id is None:
        return []
    out = []
    for sample in ReaderSample.objects.filter(reader_id=reader_id):
        got = check_sample(definition, sample.import_obj_id)
        same = got.summary == sample.expected_summary
        out.append(
            SampleResult(
                got.import_id,
                got.passed and same,
                got.deterministic,
                got.line_count,
                got.gate,
                got.first_failure
                if not same and got.passed is False
                else (None if same else "The fix changes what this earlier sample reads as."),
                got.summary,
            )
        )
    return out


@transaction.atomic
def submit(
    definition: dict[str, Any],
    sample_import_ids: list[uuid.UUID],
    submitted_by: str,
    audit: AuditActor,
    *,
    reader_id: uuid.UUID | None = None,
    note: str = "",
) -> Any:
    """Save a new reader or a new version, only when every sample passes exactly."""
    from pfm.ingestion.infrastructure.models import Reader, ReaderSample, ReaderVersion

    if not sample_import_ids:
        raise ReaderRejected("Give at least one sample statement.")
    report = validate(definition, sample_import_ids, reader_id)
    if report["schema_errors"]:
        raise ReaderRejected(
            "The reader definition is not valid.", problems=report["schema_errors"]
        )
    failing = [r for r in report["results"] if not r["passed"]]
    if failing:
        raise ReaderRejected(
            "Nothing was saved: every sample must pass the balance check, exactly.",
            results=report["results"],
        )
    key = definition["key"]
    reader = (
        Reader.objects.filter(id=reader_id).first()
        if reader_id
        else Reader.objects.filter(key=key).first()
    )
    if reader_id and reader is None:
        raise NotVisible("No such reader.")
    if reader is not None and reader.key != key:
        raise Conflict("A fix keeps the reader's key.")
    if reader is None:
        reader = Reader.objects.create(
            key=key,
            name=definition["name"],
            kind="household",
            institution_code=definition.get("institution_code"),
            statement_type=definition["statement_type"],
            created_by=audit.actor_id,
        )
        version = 1
    else:
        version = reader.current_version + 1
        reader.current_version, reader.status = version, "active"
        reader.save(update_fields=["current_version", "status"])
    sha = reader_schema.definition_sha256(definition)
    ReaderVersion.objects.create(
        reader=reader,
        version=version,
        definition=definition,
        definition_sha256=sha,
        schema_version=1,
        submitted_by=submitted_by,
        samples_passed=len(report["results"]),
        note=note[:500],
        created_by=audit.actor_id,
    )
    by_id = {str(r["import_id"]): r for r in report["results"]}
    for import_id in sample_import_ids:
        got = check_sample(definition, import_id)
        ReaderSample.objects.update_or_create(
            tenant_id=reader.tenant_id,
            reader=reader,
            import_obj_id=import_id,
            defaults={
                "added_in_version": version,
                "expected_summary": got.summary,
                "role": "original" if version == 1 else "failing",
                "created_by": audit.actor_id,
            },
        )
    record_audit(
        audit,
        "reader_submit",
        "ingestion_reader",
        reader.id,
        after={"key": key, "version": version, "samples": len(by_id)},
    )
    return reader


@transaction.atomic
def retire(reader_id: uuid.UUID, audit: AuditActor) -> Any:
    from pfm.ingestion.infrastructure.models import Reader

    reader = Reader.objects.filter(id=reader_id).first()
    if reader is None:
        raise NotVisible("No such reader.")
    reader.status = "retired"
    reader.save(update_fields=["status"])
    record_audit(audit, "reader_retire", "ingestion_reader", reader.id)
    return reader
