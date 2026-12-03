"""The audit vocabulary of the loans module (FR-029): what is recorded for every change."""

from __future__ import annotations

ACTIONS = frozenset(
    {
        "create",
        "change_terms",
        "change_settings",
        "close",
        "reopen",
        "record",
        "correct",
        "verify",
        "import",
        "reconcile",
        "break",
        "link",
        "unlink",
        "propose",
        "confirm",
        "resolve",
        "release",
    }
)
