"""Crash reports with nothing about the household in them (Principle X).

A report says which code failed and with what kind of error. Request bodies, headers, addresses,
local variables, breadcrumbs and the text of exceptions are all removed before it is sent.
"""

from __future__ import annotations

from typing import Any

from pfm.common.logging import scrub

# Ask the library not to collect any of it; scrub_event removes what still arrives.
_COLLECT_NOTHING: Any = {
    "user_info": False,
    "http_bodies": [],
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}, "response": {"mode": "off"}},
    "url_query_params": {"mode": "off"},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
}
_DROPPED = ("request", "user", "extra", "breadcrumbs", "server_name", "modules", "threads")


def scrub_event(event: Any, hint: Any) -> Any:
    for key in _DROPPED:
        event.pop(key, None)
    for error in (event.get("exception") or {}).get("values") or []:
        error.pop("value", None)  # an exception's text can quote the data that caused it
        for frame in (error.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    entry = event.get("logentry")
    if entry:
        event["logentry"] = {"message": scrub(str(entry.get("message", "")))}
    if event.get("message"):
        event["message"] = scrub(str(event["message"]))
    return event


def start_error_tracking(dsn: str, environment: str, **options: Any) -> bool:
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        data_collection=_COLLECT_NOTHING,
        max_request_body_size="never",
        max_breadcrumbs=0,
        traces_sample_rate=0.0,
        before_send=scrub_event,
        **options,
    )
    return True
