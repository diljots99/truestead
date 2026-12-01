"""T100: logs carry only allow-listed fields and never PII or account identifiers."""

from __future__ import annotations

import json
import logging
import sys

from django.conf import settings

from pfm.common.logging import ALLOWED_FIELDS, AllowListFormatter, scrub


def render(message: str, *args: object, **extra: object) -> dict[str, object]:
    record = logging.LogRecord("pfm.test", logging.INFO, __file__, 1, message, args, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return json.loads(AllowListFormatter().format(record))  # type: ignore[no-any-return]


def test_scrubbing_removes_emails_numbers_and_ids() -> None:
    text = (
        "mail owner@example.test about 123456789012 and 4111 1111 1111 1111 "
        "for 01a23186-5abd-78ec-b6e3-bc6431482bf9"
    )
    cleaned = scrub(text)
    assert "owner@example.test" not in cleaned
    assert "123456789012" not in cleaned and "4111" not in cleaned
    assert "01a23186" not in cleaned
    assert cleaned == "mail [email] about [number] and [number] for [id]"


def test_short_numbers_and_amounts_are_left_alone() -> None:
    assert (
        scrub("took 250 ms, status 201, 3 items, ₹450.00")
        == "took 250 ms, status 201, 3 items, ₹450.00"
    )


def test_only_allow_listed_fields_are_written() -> None:
    out = render(
        "request done",
        request_id="req-1",
        status=201,
        route="/entries/{id}",
        account_number="123456789012",
        email="owner@example.test",
        description="Pharmacy for mum",
    )
    assert set(out) <= {"ts", "level", "logger", "message", *ALLOWED_FIELDS}
    assert out["request_id"] == "req-1" and out["status"] == 201
    assert "account_number" not in out and "email" not in out and "description" not in out
    assert "123456789012" not in json.dumps(out) and "owner@example" not in json.dumps(out)


def test_message_arguments_are_scrubbed_too() -> None:
    out = render("failed for %s", "owner@example.test")
    assert out["message"] == "failed for [email]"


def test_an_exception_logs_its_type_but_not_its_text() -> None:
    try:
        raise ValueError("account 123456789012 is overdrawn")
    except ValueError:
        record = logging.LogRecord(
            "pfm.test", logging.ERROR, __file__, 1, "boom", (), sys.exc_info()
        )
    out = json.loads(AllowListFormatter().format(record))
    assert out["exception"] == "ValueError"
    assert "123456789012" not in json.dumps(out)


def test_the_project_logging_config_uses_the_allow_list_formatter() -> None:
    assert settings.LOGGING["handlers"]["console"]["formatter"] == "allow_list"
    assert (
        settings.LOGGING["formatters"]["allow_list"]["()"]
        == "pfm.common.logging.AllowListFormatter"
    )
