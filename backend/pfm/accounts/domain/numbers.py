"""Account-number rules (pure): normalising what a person types, and the last four digits.

Only the last four digits are ever shown or serialised. The full number is encrypted elsewhere
(infrastructure/crypto.py).
"""

from __future__ import annotations

MIN_LENGTH = 4
MAX_LENGTH = 34  # the longest IBAN; Indian accounts are 9-18 digits, cards 15-16


class InvalidAccountNumber(ValueError):
    """The number can't be an account or card number."""


def normalise_number(raw: str) -> str:
    """Upper case, with spaces and hyphens removed. Letters are kept for IBAN-style numbers."""
    cleaned = "".join(ch for ch in raw.strip().upper() if ch not in " -")
    if not cleaned.isalnum() or not cleaned.isascii():
        raise InvalidAccountNumber(
            "An account number has only letters and digits (spaces and hyphens are fine)."
        )
    if not MIN_LENGTH <= len(cleaned) <= MAX_LENGTH:
        raise InvalidAccountNumber(
            f"An account number has {MIN_LENGTH} to {MAX_LENGTH} characters; "
            f"this one has {len(cleaned)}."
        )
    return cleaned


def last4_of(normalised: str) -> str:
    return normalised[-4:]


def check_last4(normalised: str, last4: str | None) -> None:
    """When both are given they must agree (FR-004)."""
    if last4 is not None and last4_of(normalised) != last4.upper():
        raise InvalidAccountNumber(
            "The last four digits don't match the account number you entered."
        )


def valid_last4(text: str) -> str:
    """The last four characters entered on their own."""
    cleaned = text.strip().upper()
    if len(cleaned) != 4 or not cleaned.isalnum() or not cleaned.isascii():
        raise InvalidAccountNumber("Enter exactly the last 4 digits.")
    return cleaned


def mask(last4: str | None) -> str | None:
    """How the number is shown: ••1234, or nothing when it is not known."""
    return f"••{last4}" if last4 else None
