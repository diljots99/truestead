"""Fake and null adapters for development and tests (tasks T009, T018)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.credit.domain.matching import Candidate
from pfm.credit.domain.schema import ReadFailure, ReadResult


class FakePlatform:
    """A candidate pool and per-record facts held in memory."""

    def __init__(self, name: str = "fake", kinds: frozenset[str] | None = None) -> None:
        self.name = name
        self.kinds = kinds or frozenset(
            {
                "home_loan",
                "personal_loan",
                "vehicle_loan",
                "education_loan",
                "gold_loan",
                "consumer_loan",
                "credit_card",
                "credit_line",
                "other",
            }
        )
        self.candidates: dict[uuid.UUID, list[Candidate]] = {}
        self.outstanding: dict[str, Decimal | None] = {}
        self.status: dict[tuple[str, str], str] = {}
        self.statement_dates: dict[str, dt.date] = {}

    def add(self, member_id: uuid.UUID, candidate: Candidate) -> None:
        self.candidates.setdefault(member_id, []).append(candidate)

    def list_candidates(self, member_id: uuid.UUID) -> list[Candidate]:
        return list(self.candidates.get(member_id, []))

    def outstanding_as_of(self, kind: str, record_id: str, on: dt.date) -> Decimal | None:
        return self.outstanding.get(record_id)

    def payment_status(self, kind: str, record_id: str, month: dt.date) -> str | None:
        return self.status.get((record_id, f"{month.year:04d}-{month.month:02d}"))

    def next_statement_date(self, record_id: str, on: dt.date) -> dt.date | None:
        return self.statement_dates.get(record_id)


class FakeReader:
    """Returns a prepared result for a document id (tests and the fixture command)."""

    reader_id = "fake"
    reader_version = "1"
    read_method = "built_in"

    def __init__(self) -> None:
        self.results: dict[uuid.UUID, ReadResult | ReadFailure] = {}

    def read(self, document_id: uuid.UUID, bureau_hint: str | None) -> ReadResult | ReadFailure:
        return self.results.get(
            document_id, ReadFailure("No reader recognised this report layout.")
        )


class RecordingReminders:
    def __init__(self) -> None:
        self.scheduled: dict[tuple[str, uuid.UUID], tuple[dt.date, str]] = {}

    def schedule(self, kind: str, member_id: uuid.UUID, due: dt.date, text: str) -> None:
        self.scheduled[(kind, member_id)] = (due, text)

    def cancel(self, kind: str, member_id: uuid.UUID) -> None:
        self.scheduled.pop((kind, member_id), None)


class NullReminders:
    """Until the reminder service registers, due dates show on the overview instead."""

    def schedule(self, kind: str, member_id: uuid.UUID, due: dt.date, text: str) -> None:
        return None

    def cancel(self, kind: str, member_id: uuid.UUID) -> None:
        return None
