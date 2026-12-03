"""T136, T141: AI suggestions are opt-in, redacted, capped, never applied and never leak the key."""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx
import pytest
import yaml  # type: ignore[import-untyped]
from django.conf import settings as django_settings
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.audit.infrastructure.models import AuditRecord
from pfm.categorisation.application import ai
from pfm.categorisation.infrastructure import ai_provider, tasks
from pfm.categorisation.infrastructure.models import AiProviderCredential, Suggestion
from pfm.common.problems import Problem

pytestmark = pytest.mark.django_db
KEY = "sk-test-0123456789"


class Spy:
    def __init__(self, reply: str | None) -> None:
        self.reply, self.asked = reply, []

    def __call__(self, api_key: str) -> Any:
        assert api_key == KEY
        return self

    def suggest(self, payee_text: str, names: list[str]) -> str | None:
        self.asked.append((payee_text, names))
        return self.reply


@pytest.fixture(autouse=True)
def reset() -> Any:
    yield
    ai.set_factory(None)


def turn_on(cap: int = 200) -> None:
    ai.save_key("anthropic", KEY, cap, SYSTEM)


def test_without_a_key_nothing_is_asked_and_the_status_is_off(household: Any, poster: Any) -> None:
    spy = Spy("Groceries")
    ai.set_factory(spy)
    poster("Corner Shop")
    assert ai.suggest_for_untagged() == 0 and spy.asked == []
    assert ai.status()["enabled"] is False
    assert tasks.suggest_with_ai(str(household["tenant"].id)) == 0


def test_one_request_per_payee_with_redacted_text_and_low_confidence(
    household: Any, poster: Any
) -> None:
    spy = Spy("Groceries")
    ai.set_factory(spy)
    turn_on()
    poster("Corner Shop 9876543210")
    poster("Corner Shop 9876543210", date="2026-11-04")
    poster("Other Place")
    assert ai.suggest_for_untagged() >= 2
    assert len(spy.asked) == 2
    assert all("9876543210" not in text for text, _ in spy.asked)
    sugg = Suggestion.objects.filter(source="ai")
    assert sugg.count() >= 2 and {str(s.confidence) for s in sugg} == {"0.4000"}
    assert {s.state for s in sugg} == {"pending"}
    assert ai.suggest_for_untagged() == 0  # nothing new: the lines already have a suggestion
    audit = AuditRecord.objects.filter(action="ai_suggest").first()
    assert (
        audit is not None
        and "Corner" not in str(audit.after)
        and "redacted_sha256" in str(audit.after)
    )


def test_a_reply_outside_the_list_is_discarded_and_the_daily_cap_holds(
    household: Any, poster: Any
) -> None:
    spy = Spy("Not a category")
    ai.set_factory(spy)
    turn_on(cap=1)
    poster("Alpha Shop")
    poster("Beta Shop")
    assert ai.suggest_for_untagged() == 0
    assert len(spy.asked) == 1  # the cap stops the second payee
    assert AiProviderCredential.objects.get().used_today == 1
    AiProviderCredential.objects.update(used_on=dt.date(2020, 1, 1))
    ai.suggest_for_untagged()
    assert AiProviderCredential.objects.get().used_today == 1  # a new day starts again


def test_saving_validates_and_revoking_removes_the_key(household: Any) -> None:
    with pytest.raises(Problem):
        ai.save_key("other", KEY, 10, SYSTEM)
    with pytest.raises(Problem):
        ai.save_key("anthropic", "short", 10, SYSTEM)
    with pytest.raises(Problem):
        ai.save_key("anthropic", KEY, 0, SYSTEM)
    turn_on()
    row = AiProviderCredential.objects.get()
    assert KEY.encode() not in bytes(row.key_ciphertext)
    turn_on(cap=5)  # saving again replaces the row
    assert AiProviderCredential.objects.count() == 1
    assert ai.status() == {
        "enabled": True,
        "provider": "anthropic",
        "daily_group_cap": 5,
        "last_used_at": None,
    }
    ai.revoke(SYSTEM)
    ai.revoke(SYSTEM)
    assert ai.status()["enabled"] is False and not AiProviderCredential.objects.exists()


def test_the_endpoint_never_returns_the_key_and_needs_reauthentication(
    owner_client: APIClient, member: Any, monkeypatch: Any
) -> None:
    import pfm.categorisation.api.views as views

    body = {"provider": "anthropic", "api_key": KEY, "daily_group_cap": 50}
    monkeypatch.setattr(views, "recently_authenticated", lambda _r: False)
    denied = owner_client.put("/api/v1/categorisation/ai-provider", body, format="json")
    assert denied.status_code == 401
    monkeypatch.setattr(views, "recently_authenticated", lambda _r: True)
    saved = owner_client.put("/api/v1/categorisation/ai-provider", body, format="json")
    assert saved.status_code == 200 and KEY not in saved.content.decode()
    got = owner_client.get("/api/v1/categorisation/ai-provider")
    assert got.json()["enabled"] is True and KEY not in got.content.decode()
    client, _ = member
    assert client.get("/api/v1/categorisation/ai-provider").status_code == 403
    assert owner_client.delete("/api/v1/categorisation/ai-provider").status_code == 204
    assert owner_client.get("/api/v1/categorisation/ai-provider").json()["enabled"] is False


def test_no_schema_can_carry_the_key_back_to_the_client() -> None:
    path = (
        django_settings.BASE_DIR.parent
        / "specs"
        / "005-categorisation-budgets"
        / "contracts"
        / "openapi.yaml"
    )
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))

    def walk(node: Any, trail: str = "") -> list[str]:
        found: list[str] = []
        if isinstance(node, dict):
            props = node.get("properties", {})
            for name, prop in props.items():
                risky = any(w in name.lower() for w in ("api_key", "key_ciphertext", "secret"))
                if risky and not (isinstance(prop, dict) and prop.get("writeOnly")):
                    found.append(f"{trail}/{name}")
            for key, value in node.items():
                found += walk(value, f"{trail}/{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                found += walk(value, f"{trail}[{i}]")
        return found

    assert walk(spec) == []


def test_the_adapter_returns_the_reply_or_nothing() -> None:
    def respond(status: int, text: str) -> ai_provider.AnthropicSuggester:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["x-api-key"] == KEY
            return httpx.Response(status, json={"content": [{"type": "text", "text": text}]})

        return ai_provider.AnthropicSuggester(
            KEY, httpx.Client(transport=httpx.MockTransport(handler))
        )

    assert respond(200, "Groceries").suggest("Shop", ["Groceries"]) == "Groceries"
    assert respond(200, "NONE").suggest("Shop", ["Groceries"]) is None
    assert respond(200, "").suggest("Shop", ["Groceries"]) is None
    assert respond(500, "x").suggest("Shop", ["Groceries"]) is None
    assert isinstance(ai._build(KEY), ai_provider.AnthropicSuggester)
