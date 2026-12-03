"""Composition root for investments: register statement kinds with F03 (ingestion-port.md)."""

from __future__ import annotations


def connect() -> None:
    from pfm.identity.application import people
    from pfm.investments.application import shares
    from pfm.investments.application.imports import registration

    registration.register_kinds()
    # a person who holds a share of a holding can't be made inactive
    people.register_deactivation_guard(shares.holders_guard)
