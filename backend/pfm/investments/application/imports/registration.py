"""Register the investment statement kinds with F03 (research R12). The reader definitions are
added per kind when real statements are available to build and verify them against; until then a
kind has its gate and posting adapter and no reader."""

from __future__ import annotations

from pfm.investments.application.imports import service


def register_kinds() -> None:
    from pfm.ingestion.application.kinds import register_statement_kind

    for kind in service.KINDS:
        register_statement_kind(
            kind, service.READERS.get(kind, []), service.gate_for(kind), service.apply_for(kind)
        )
