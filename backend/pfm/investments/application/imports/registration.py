"""Register the investment statement kinds with F03 (research R12): each kind's reader (a detection
definition and a reviewed hook), its unit or money gate and its posting adapter. The broker kinds
have no built-in reader: a household's own reader definition feeds them."""

from __future__ import annotations

from pfm.investments.application.imports import service


def register_kinds() -> None:
    from pfm.ingestion.application.kinds import register_reader_hook, register_statement_kind
    from pfm.investments.infrastructure import readers

    service.READERS.update(readers.register(register_reader_hook))
    for kind in service.KINDS:
        register_statement_kind(
            kind, service.READERS.get(kind, []), service.gate_for(kind), service.apply_for(kind)
        )
