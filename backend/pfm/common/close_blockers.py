"""Close blockers: a module that keeps something open on an account says so here.

F02 asks before closing an account; the cards module answers (an active EMI plan keeps a card
open). The accounts module never imports cards (Principle VII); each blocker registers itself in
its own composition root.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

Blocker = Callable[[uuid.UUID], list[str]]
_blockers: list[Blocker] = []


def register(blocker: Blocker) -> None:
    _blockers.append(blocker)


def blocking_reasons(account_id: uuid.UUID) -> list[str]:
    """Every reason, in plain words, why the account cannot be closed now."""
    reasons: list[str] = []
    for blocker in _blockers:
        reasons.extend(blocker(account_id))
    return reasons


def clear() -> None:
    """Forget blockers (tests only)."""
    _blockers.clear()
