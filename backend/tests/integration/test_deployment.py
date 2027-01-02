"""What a server deployment relies on: probes, the runtime database role and closed sign-up."""

from __future__ import annotations

import logging
from pathlib import Path

import boto3  # type: ignore[import-untyped]
import pytest
from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient
from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from django.core.management import call_command
from django.test import Client, override_settings

from config.settings import database_from_url
from pfm.common import error_tracking, output_files, probes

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
    everything: list[bytes] = []

    class Capture(Transport):
        def capture_envelope(self, envelope: object) -> None:
            for item in envelope.items:  # type: ignore[attr-defined]
                everything.append(item.payload.get_bytes())
                if item.type == "event":
                    sent.append(item.payload.json)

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
        log = logging.getLogger("pfm.test")
        # Joined at run time: a report quotes this file, so the whole word must not be in it.
        argument = "-".join(("secret", "log", "argument"))
        log.warning("paid %s", argument)
        log.error("failed for %s", argument)
        sentry_sdk.flush()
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
    assert b"secret-log-argument" not in b"".join(everything)
    for secret in ("secret-local", "secret-breadcrumb", "secret@", "123456789012"):
        assert secret not in text
    assert "value" not in sent[0]["exception"]["values"][0]  # type: ignore[index]


def test_a_log_message_in_a_crash_report_is_scrubbed() -> None:
    event = {"logentry": {"message": "paid 123456789012", "params": ["secret"]}}
    scrubbed = error_tracking.scrub_event(event, None)
    assert set(scrubbed["logentry"]) == {"message"}
    assert "123456789012" not in scrubbed["logentry"]["message"]


def test_readiness_reports_a_failing_database_and_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("unreachable")

    monkeypatch.setattr(probes.connection, "cursor", broken)
    monkeypatch.setattr(probes.cache, "set", broken)
    assert probes.ready() == {"database": False, "cache": False}


def test_an_image_can_say_where_secret_files_go(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("PFM_OUTPUT_DIR", raising=False)
    usual = output_files.output_file(".env.local-token")
    assert usual.name == output_files.shown(usual) == ".env.local-token"
    monkeypatch.setenv("PFM_OUTPUT_DIR", str(tmp_path))
    moved = output_files.output_file(".env.local-token")
    assert moved == tmp_path / ".env.local-token" and output_files.shown(moved) == str(moved)


class FakeS3:
    def __init__(self, code: str) -> None:
        self.code, self.created = code, []  # type: ignore[var-annotated]

    def head_bucket(self, **kwargs: str) -> None:
        if self.code:
            raise ClientError({"Error": {"Code": self.code}}, "HeadBucket")

    def create_bucket(self, **kwargs: object) -> None:
        self.created.append(kwargs)


@pytest.mark.parametrize(("code", "made"), [("", 0), ("404", 1)])
def test_the_bucket_is_created_only_when_it_is_missing(
    monkeypatch: pytest.MonkeyPatch, code: str, made: int
) -> None:
    fake = FakeS3(code)
    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)
    with override_settings(STORAGE_BACKEND="s3", S3_REGION="ap-south-1"):
        call_command("ensure_bucket")
    assert len(fake.created) == made
    if made:
        assert fake.created[0]["CreateBucketConfiguration"] == {"LocationConstraint": "ap-south-1"}


def test_refused_storage_keys_are_reported_not_worked_around(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeS3("403")
    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)
    with override_settings(STORAGE_BACKEND="s3"), pytest.raises(ClientError):
        call_command("ensure_bucket")
    assert fake.created == []


@pytest.mark.parametrize("exists", [False, True])
def test_the_azure_container_is_created_once(monkeypatch: pytest.MonkeyPatch, exists: bool) -> None:
    made: list[str] = []

    class Service:
        def create_container(self, name: str) -> None:
            if exists:
                raise ResourceExistsError("there already")
            made.append(name)

    monkeypatch.setattr(BlobServiceClient, "from_connection_string", lambda *a, **k: Service())
    with override_settings(STORAGE_BACKEND="azure", AZURE_CONTAINER="docs"):
        call_command("ensure_bucket")
    assert made == ([] if exists else ["docs"])


def test_nothing_is_created_for_documents_kept_in_memory() -> None:
    with override_settings(STORAGE_BACKEND="memory"):
        call_command("ensure_bucket")
