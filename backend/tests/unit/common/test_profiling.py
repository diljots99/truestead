"""The development request profiler (pfm/common/profiling.py)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory
from django.urls import resolve

from pfm.common import profiling


def _view_with_queries(request: HttpRequest) -> HttpResponse:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.execute("SELECT 2")
    return HttpResponse("ok", status=201)


def _routed(path: str) -> HttpRequest:
    request = RequestFactory().get(path)
    request.resolver_match = resolve("/api/v1/schema")
    return request


@pytest.fixture
def log_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "profile.log"
    monkeypatch.setenv("PROFILE_LOG", str(path))
    monkeypatch.setenv("PROFILE_SLOW_MS", "0")
    monkeypatch.delenv("PROFILE_CPROFILE", raising=False)
    return path


def test_a_slow_request_is_logged_with_route_status_time_and_query_counts(
    db: None, log_file: Path
) -> None:
    middleware = profiling.ProfilingMiddleware(_view_with_queries)
    response = middleware(_routed("/api/v1/schema?secret=1"))
    assert response.status_code == 201
    [line] = log_file.read_text(encoding="utf-8").splitlines()
    assert " GET /api/v1/schema 201 " in line
    assert "queries=2 " in line and "sql=" in line
    assert "secret" not in line  # query strings never reach the log


def test_a_fast_request_is_not_logged(
    db: None, log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROFILE_SLOW_MS", "60000")
    profiling.ProfilingMiddleware(_view_with_queries)(_routed("/api/v1/schema"))
    assert not log_file.exists()


def test_cprofile_adds_a_summary_of_the_slow_request(
    db: None, log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROFILE_CPROFILE", "1")
    monkeypatch.setenv("PROFILE_CPROFILE_TOP", "5")
    profiling.ProfilingMiddleware(_view_with_queries)(_routed("/api/v1/schema"))
    text = log_file.read_text(encoding="utf-8")
    assert "GET /api/v1/schema 201" in text and "cumulative" in text


def test_an_exception_still_stops_the_profile_and_propagates(
    db: None, log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROFILE_CPROFILE", "1")

    def boom(request: HttpRequest) -> HttpResponse:
        raise RuntimeError("view failed")

    with pytest.raises(RuntimeError, match="view failed"):
        profiling.ProfilingMiddleware(boom)(_routed("/api/v1/schema"))
    assert not log_file.exists()


def test_unrouted_requests_get_a_placeholder_and_the_default_log_is_in_the_temp_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert profiling.route_template(RequestFactory().get("/nowhere")) == "(unrouted)"
    monkeypatch.delenv("PROFILE_LOG", raising=False)
    path = profiling.default_log_path()
    assert path.name == "truestead-profile.log"
    assert path.parent == Path(__import__("tempfile").gettempdir())
    assert profiling.ProfilingMiddleware(_view_with_queries).log_path == path


def test_route_templates_keep_parameters_unfilled(rf: Any) -> None:
    request = rf.get("/api/v1/accounts/0198d3a0-0000-7000-8000-000000000000")
    request.resolver_match = type("M", (), {"route": "api/v1/accounts/<uuid:id>"})()
    assert profiling.route_template(request) == "/api/v1/accounts/<uuid:id>"


def test_the_toolbar_callback_says_yes_for_json_calls(rf: Any) -> None:
    assert profiling.show_toolbar(rf.get("/api/v1/schema")) is True


def test_the_profiler_and_toolbar_are_off_in_the_test_settings(settings: Any) -> None:
    assert settings.ENABLE_PROFILING is False and settings.ENABLE_DEBUG_TOOLBAR is False
    assert "pfm.common.profiling.ProfilingMiddleware" not in settings.MIDDLEWARE


def test_milliseconds_are_formatted_from_integer_nanoseconds() -> None:
    assert profiling.millis(1_234_567_890) == "1234.5"
    assert profiling.millis(0) == "0.0"
