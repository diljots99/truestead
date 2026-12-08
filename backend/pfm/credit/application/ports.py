"""Ports credit calls out through (plan.md A2 to A6, research R3, R6, R11, R19).

Credit imports no business module. Accounts, cards and loans register a `PlatformCreditAccounts`
provider; ingestion registers a `ReportReading` reader; the reminder service registers `Reminders`.
Until they do, null adapters keep every flow working and the screens say what is missing, so
"unknown" is never claimed against a module that did not answer (research OQ-3).
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from pfm.credit.domain.matching import Candidate
from pfm.credit.domain.schema import ReadFailure, ReadResult


class PlatformCreditAccounts(Protocol):
    name: str
    kinds: frozenset[str]  # the platform kinds this provider answers for

    def list_candidates(self, member_id: uuid.UUID) -> list[Candidate]: ...

    def outstanding_as_of(self, kind: str, record_id: str, on: dt.date) -> Decimal | None: ...

    def payment_status(self, kind: str, record_id: str, month: dt.date) -> str | None:
        """'on_time', 'late' or None when the platform has no record for that month."""

    def next_statement_date(self, record_id: str, on: dt.date) -> dt.date | None: ...


class ReportReading(Protocol):
    reader_id: str
    reader_version: str
    read_method: str  # built_in, household_reader, ai_assisted

    def read(self, document_id: uuid.UUID, bureau_hint: str | None) -> ReadResult | ReadFailure: ...


class Reminders(Protocol):
    def schedule(self, kind: str, member_id: uuid.UUID, due: dt.date, text: str) -> None: ...

    def cancel(self, kind: str, member_id: uuid.UUID) -> None: ...


class MemberDirectory(Protocol):
    def display_name(self, member_id: uuid.UUID) -> str: ...

    def pan_index(self, member_id: uuid.UUID) -> bytes | None:
        """Keyed hash of the member's PAN if the platform stores one, else None."""


class BureauFeed(Protocol):
    """The officially authorised integration of FR-004. No adapter is shipped."""

    def fetch(self, member_id: uuid.UUID) -> ReadResult: ...


@dataclass
class Ports:
    providers: list[PlatformCreditAccounts] = field(default_factory=list)
    reader: ReportReading | None = None
    reminders: Reminders | None = None
    directory: MemberDirectory | None = None
    bureau_feed: BureauFeed | None = None


_ports = Ports()


def get_ports() -> Ports:
    return _ports


def register_provider(provider: PlatformCreditAccounts) -> None:
    if all(p.name != provider.name for p in _ports.providers):
        _ports.providers.append(provider)


def set_reader(reader: ReportReading | None) -> None:
    _ports.reader = reader


def set_reminders(reminders: Reminders | None) -> None:
    _ports.reminders = reminders


def set_directory(directory: MemberDirectory | None) -> None:
    _ports.directory = directory


def reset() -> None:
    """Forget every registration. Tests only."""
    global _ports
    _ports = Ports()


def covered_kinds() -> set[str]:
    return {k for p in _ports.providers for k in p.kinds}


def reader() -> ReportReading:
    """The registered reader, else the built-in synthetic-layout reader."""
    if _ports.reader is None:
        from pfm.credit.infrastructure.readers import BuiltInReader

        _ports.reader = BuiltInReader()
    return _ports.reader


def reminders() -> Reminders:
    if _ports.reminders is None:
        from pfm.credit.infrastructure.adapters.fakes import NullReminders

        _ports.reminders = NullReminders()
    return _ports.reminders


def directory() -> MemberDirectory:
    if _ports.directory is None:
        from pfm.credit.infrastructure.adapters.directory import IdentityDirectory

        _ports.directory = IdentityDirectory()
    return _ports.directory
