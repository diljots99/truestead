"""Start-up registration of the built-in readers (composition root)."""

from pfm.ingestion.domain import hooks


def register_builtins() -> None:
    hooks.register_all()
