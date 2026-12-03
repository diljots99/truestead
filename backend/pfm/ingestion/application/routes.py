"""Mail routes: collected mail from a watched sender is handed to a module's handler (F20, F10).

The handler receives the stored vault document id and the sender; it returns True when it took the
message. A message no route takes is read as a bank statement or alert, or ignored.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class MailRoute:
    sender: str  # an exact address, lower case
    handler: Callable[[uuid.UUID, str], bool]


_routes: list[MailRoute] = []


def register_mail_route(sender_rule: str, handler: Callable[[uuid.UUID, str], bool]) -> None:
    _routes.append(MailRoute(sender_rule.strip().lower(), handler))


def route_for(sender: str) -> list[MailRoute]:
    return [r for r in _routes if r.sender == sender.strip().lower()]


def clear() -> None:
    _routes.clear()
