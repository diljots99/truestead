"""Bin and backup retention arithmetic (FR-029, FR-032c). Pure Python."""

from __future__ import annotations

import datetime as dt


def purge_at(binned_at: dt.datetime, bin_days: int) -> dt.datetime:
    return binned_at + dt.timedelta(days=bin_days)


def is_purge_due(binned_at: dt.datetime, now: dt.datetime, bin_days: int) -> bool:
    return now >= purge_at(binned_at, bin_days)


def backup_copy_due(purged_at: dt.datetime, now: dt.datetime, backup_days: int) -> bool:
    """Has a purged object's backup copy been kept long enough to delete?"""
    return now - purged_at > dt.timedelta(days=backup_days)


def dump_expired(dump_date: dt.date, today: dt.date, backup_days: int) -> bool:
    return (today - dump_date).days > backup_days
