"""What a server deployment relies on: probes, the runtime database role and closed sign-up."""

from __future__ import annotations

import pytest
from django.test import Client, override_settings

from config.settings import database_from_url
from pfm.common import probes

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
