"""What a server deployment relies on: probes, the runtime database role and closed sign-up."""

from __future__ import annotations

import pytest
from django.test import Client, override_settings

from config.settings import database_from_url
from pfm.common import error_tracking, probes

pytestmark = pytest.mark.django_db


def test_the_probes_answer_without_a_sign_in_or_an_allowed_host() -> None:
    client = Client()
    assert client.get("/healthz", headers={"host": "10.0.0.7"}).json() == {"status": "ok"}
    ready = client.get("/readyz", headers={"host": "10.0.0.7"})
    assert ready.status_code == 200 and ready.json() == {"database": True, "cache": True}


def test_readyz_says_which_dependency_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probes, "ready", lambda: {"database": False, "cache": True})
    assert Client().get("/readyz").status_code == 503


def test_the_database_url_carries_ssl_options_and_the_runtime_role() -> None:
    url = "postgresql://u:p@db:5432/app?sslmode=require&unknown=1"
    assert database_from_url(url, role="pfm_app")["OPTIONS"] == {
        "connect_timeout": 5,
        "sslmode": "require",
        "options": "-c role=pfm_app",
    }


@override_settings(ALLOW_SIGNUP=False)
def test_sign_up_can_be_closed() -> None:
    response = Client().post(
        "/api/auth/signup/",
        {"email": "x@example.test", "password1": "test-only-pw-1", "password2": "test-only-pw-1"},
    )
    assert b"closed" in response.content.lower()


def test_crash_reports_carry_no_household_data() -> None:
    import sentry_sdk
    from sentry_sdk.transport import Transport

    sent: list[dict[str, object]] = []

    class Capture(Transport):
        def capture_envelope(self, envelope: object) -> None:
            sent.extend(i.payload.json for i in envelope.items if i.type == "event")  # type: ignore[attr-defined]

    assert error_tracking.start_error_tracking("", "test") is False
    assert error_tracking.start_error_tracking(
        "https://key@errors.example.test/1", "test", transport=Capture
    )
    try:
        balance = "secret-local-4111111111111111"
        sentry_sdk.add_breadcrumb(message="secret-breadcrumb")
        sentry_sdk.set_user({"email": "secret@example.test"})
        try:
            raise ValueError(f"secret-exception-text {balance[:6]}")
        except ValueError:
            sentry_sdk.capture_exception()
        sentry_sdk.capture_message("secret@example.test paid 123456789012")
    finally:
        sentry_sdk.init()  # off again for the other tests
    # A report quotes the source around an error (this test's own lines). That is code, not data.
    for event in sent:
        for error in event.get("exception", {}).get("values", []):  # type: ignore[attr-defined]
            for frame in error["stacktrace"]["frames"]:
                assert "vars" not in frame
                for quoted in ("pre_context", "context_line", "post_context"):
                    frame.pop(quoted, None)
    text = repr(sent)
    assert len(sent) == 2 and "ValueError" in text
    for secret in ("secret-local", "secret-breadcrumb", "secret@", "123456789012"):
        assert secret not in text
    assert "value" not in sent[0]["exception"]["values"][0]  # type: ignore[index]
