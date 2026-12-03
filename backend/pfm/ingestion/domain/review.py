"""Review reasons and what the owner can do about each (FR-031, data-model ReviewItem)."""

from __future__ import annotations

REASONS: dict[str, tuple[str, ...]] = {
    "password_needed": ("unlock",),
    "account_needed": ("choose_account", "create_account"),
    "account_ambiguous": ("choose_account",),
    "format_unrecognised": ("map_columns", "ask_assistant", "supply_document"),
    "reader_needs_fix": ("ask_assistant", "supply_document"),
    "gate_failed": ("correct_lines", "supply_document", "ask_assistant"),
    "duplicates_to_decide": ("decide_matches",),
    "locked_period": ("unlock_period", "supply_document"),
    "scanned_uncertain": ("correct_lines", "confirm"),
    "overlap_mismatch": ("supply_document",),
    "opening_gap": ("confirm", "supply_document"),
    "opening_balance_needed": ("enter_balance",),
    "lines_outside_period": ("confirm", "correct_lines"),
    "alert_account_unknown": ("choose_account",),
    "ai_read_review": ("correct_lines", "confirm"),
}

# Reasons that a click can resolve without changing the data; the rest need the data changed.
CONFIRMABLE = {"opening_gap", "lines_outside_period", "scanned_uncertain", "ai_read_review"}


def actions(reason: str) -> tuple[str, ...]:
    return REASONS[reason]


def is_valid(reason: str) -> bool:
    return reason in REASONS
