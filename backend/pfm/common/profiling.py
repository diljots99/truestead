"""Development-only request profiler: all of the project's own profiling code lives here.

Switched on by `PROFILE_REQUESTS=1` (and only while DEBUG is on; see `config/settings.py`). For
each request it measures wall time, SQL query count and SQL time, and appends one line per slow
request to a log file under the system temp directory (never inside the repository):

    2026-12-08T10:15:02+05:30 GET /api/v1/accounts/{id} 200 1234.5ms queries=41 sql=210.3ms

Environment:
- PROFILE_REQUESTS        1 to enable (default off; the middleware is not even installed when off).
- PROFILE_SLOW_MS         a request at or above this many milliseconds is logged (default 1000).
- PROFILE_LOG             log file path (default `<system temp>/truestead-profile.log`).
- PROFILE_CPROFILE        1 to also record a cProfile summary of slow requests (adds overhead to
                          every request while on, so it is a second switch).
- PROFILE_CPROFILE_TOP    how many functions the summary lists (default 15).

The log holds method, route template, status and numbers only: no query parameters, bodies,
headers or SQL text, so it carries no household data.
"""

from __future__ import annotations

import cProfile
import io
import os
import pstats
import re
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from django.db import connection
from django.http import HttpRequest, HttpResponse

DEFAULT_SLOW_MS = 1000
DEFAULT_TOP = 15
_write_lock = threading.Lock()


def default_log_path() -> Path:
    return Path(tempfile.gettempdir()) / "truestead-profile.log"


def route_template(request: HttpRequest) -> str:
    """The URL pattern with its parameters unfilled, so ids never reach the log."""
    match = getattr(request, "resolver_match", None)
    route = getattr(match, "route", "") if match else ""
    if not route:
        return "(unrouted)"
    return "/" + route.lstrip("^").replace("\\Z", "").replace("$", "").lstrip("/")


class QueryMeter:
    """A database execute wrapper that counts statements and adds up their time."""

    def __init__(self) -> None:
        self.count = 0
        self.nanoseconds = 0

    def __call__(
        self, execute: Callable[..., Any], sql: Any, params: Any, many: Any, ctx: Any
    ) -> Any:
        started = time.perf_counter_ns()
        try:
            return execute(sql, params, many, ctx)
        finally:
            self.count += 1
            self.nanoseconds += time.perf_counter_ns() - started


def millis(nanoseconds: int) -> str:
    """Nanoseconds as milliseconds with one decimal, in integers (no float arithmetic)."""
    return f"{nanoseconds // 1_000_000}.{nanoseconds // 100_000 % 10}"


def format_line(
    now: datetime, method: str, path: str, status: int, ns: int, queries: int, sql_ns: int
) -> str:
    return (
        f"{now.isoformat(timespec='seconds')} {method} {path} {status} "
        f"{millis(ns)}ms queries={queries} sql={millis(sql_ns)}ms"
    )


def summarise(profile: cProfile.Profile, top: int) -> str:
    out = io.StringIO()
    stats = pstats.Stats(profile, stream=out)
    stats.sort_stats("cumulative").print_stats(top)
    # Long absolute paths drown the table: show them from `pfm/` or `site-packages/` on.
    text = re.sub(r"\S*[\\/](pfm|site-packages)[\\/]", r"\1/", out.getvalue())
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


class ProfilingMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.slow_ns = int(os.environ.get("PROFILE_SLOW_MS") or DEFAULT_SLOW_MS) * 1_000_000
        self.log_path = Path(os.environ.get("PROFILE_LOG") or default_log_path())
        self.use_cprofile = os.environ.get("PROFILE_CPROFILE", "").lower() in {"1", "true", "yes"}
        self.top = int(os.environ.get("PROFILE_CPROFILE_TOP") or DEFAULT_TOP)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        meter = QueryMeter()
        profile = cProfile.Profile() if self.use_cprofile else None
        started = time.perf_counter_ns()
        with connection.execute_wrapper(meter):
            if profile is not None:
                profile.enable()
            try:
                response = self.get_response(request)
            finally:
                if profile is not None:
                    profile.disable()
        elapsed = time.perf_counter_ns() - started
        if elapsed >= self.slow_ns:
            self.record(request, response.status_code, elapsed, meter, profile)
        return response

    def record(
        self,
        request: HttpRequest,
        status: int,
        elapsed: int,
        meter: QueryMeter,
        profile: cProfile.Profile | None,
    ) -> None:
        line = format_line(
            datetime.now().astimezone(),
            request.method or "-",
            route_template(request),
            status,
            elapsed,
            meter.count,
            meter.nanoseconds,
        )
        if profile is not None:
            line += "\n" + summarise(profile, self.top) + "\n"
        with _write_lock, self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def show_toolbar(request: HttpRequest) -> bool:
    """Debug toolbar callback: always on while the flag is on, so JSON calls reach its history.

    The settings only add the toolbar when DEBUG and ENABLE_DEBUG_TOOLBAR are both on.
    """
    return True
