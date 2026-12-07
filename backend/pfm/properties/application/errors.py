"""Domain errors raised by property services; the API turns them into problem details."""

from __future__ import annotations


class PropertyError(Exception):
    code = "property_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(PropertyError):
    code = "not_found"


class AlreadyManaged(PropertyError):
    code = "property_already_managed"


class Conflict(PropertyError):
    code = "conflict"


class Invalid(PropertyError):
    code = "invalid"


class PortUnavailable(PropertyError):
    code = "port_unavailable"
