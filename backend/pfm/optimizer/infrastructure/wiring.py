"""Composition root: connects the optimizer to the other modules at startup."""

from __future__ import annotations


def register() -> None:
    from pfm.optimizer.application import ports
    from pfm.optimizer.infrastructure.adapters import default_ports

    ports.set_factory(default_ports)
