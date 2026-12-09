"""Register the salary slip kind with statement ingestion (composition root, called from apps)."""

from __future__ import annotations

from pfm.payroll.application import service
from pfm.payroll.infrastructure import readers


def connect() -> None:
    from pfm.ingestion.application.kinds import register_reader_hook, register_statement_kind

    register_reader_hook(readers.HOOK, readers.hook)
    register_statement_kind(service.KIND, [readers.definition()], service.gate, service.apply)
