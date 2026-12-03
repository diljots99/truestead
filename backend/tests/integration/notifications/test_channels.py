"""T097, T099: channel settings, verification and per-member isolation with fake providers."""

from __future__ import annotations

import pytest

from pfm.notifications.application import publish
from tests.integration.notifications.conftest import at, call

pytestmark = pytest.mark.django_db


def test_settings_lists_every_channel_with_in_app_always_on(owner_client) -> None:
    body = call(owner_client, "get", "/me/notification-settings").json()
    channels = {c["channel"]: c for c in body["channels"]}
    assert set(channels) == {"in_app", "email", "web_push", "telegram", "whatsapp", "sms"}
    assert channels["in_app"]["enabled"] and channels["in_app"]["verified"]
    assert not channels["email"]["enabled"]
    assert channels["whatsapp"]["availability"] == "coming_soon"
    assert channels["sms"]["availability"] == "coming_soon"
    assert channels["email"]["availability"] == "available"
    assert (body["quiet_start"], body["quiet_end"]) == ("22:00", "08:00")


def test_in_app_cannot_be_disabled_and_coming_soon_refuses(owner_client) -> None:
    off = call(owner_client, "patch", "/me/channels/in_app", {"enabled": False})
    assert off.status_code == 422 and off.json()["code"] == "in_app_cannot_be_disabled"
    soon = call(owner_client, "patch", "/me/channels/whatsapp", {"enabled": True})
    assert soon.status_code == 422 and soon.json()["code"] == "channel_coming_soon"
    assert call(owner_client, "patch", "/me/channels/in_app", {"address": "x"}).status_code == 422
    assert call(owner_client, "post", "/me/channels/in_app/verification").status_code == 422
    assert call(owner_client, "post", "/me/channels/sms/verification").status_code == 422


def test_email_address_must_be_verified_before_it_is_used(owner_client, fakes) -> None:
    bad = call(owner_client, "patch", "/me/channels/email", {"address": "not-an-address"})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_address"
    assert call(owner_client, "post", "/me/channels/email/verification").status_code == 422
    ok = call(
        owner_client,
        "patch",
        "/me/channels/email",
        {"address": "owner@example.test", "enabled": True},
    )
    assert ok.status_code == 200
    row = ok.json()
    assert row["address_hint"] == "o***@example.test" and not row["verified"]
    assert "owner@example.test" not in str(row)
    started = call(owner_client, "post", "/me/channels/email/verification")
    assert started.status_code == 202 and started.json()["method"] == "email_link"
    code = fakes["email"].verification_code()
    wrong = call(owner_client, "put", "/me/channels/email/verification", {"code": "nope"})
    assert wrong.status_code == 422 and wrong.json()["code"] == "invalid_code"
    done = call(owner_client, "put", "/me/channels/email/verification", {"code": code})
    assert done.status_code == 200 and done.json()["verified"]
    reuse = call(owner_client, "put", "/me/channels/email/verification", {"code": code})
    assert reuse.status_code == 422
    changed = call(owner_client, "patch", "/me/channels/email", {"address": "other@example.test"})
    assert not changed.json()["verified"]  # a new address is proved again


def test_code_attempts_are_limited_and_codes_expire(owner_client, fakes, member_id) -> None:
    from tests.integration.notifications.conftest import set_now

    call(owner_client, "patch", "/me/channels/email", {"address": "owner@example.test"})
    call(owner_client, "post", "/me/channels/email/verification")
    code = fakes["email"].verification_code()
    for _ in range(5):
        assert (
            call(
                owner_client, "put", "/me/channels/email/verification", {"code": "bad"}
            ).status_code
            == 422
        )
    blocked = call(owner_client, "put", "/me/channels/email/verification", {"code": code})
    assert blocked.status_code == 422 and "Too many" in blocked.json()["detail"]
    call(owner_client, "post", "/me/channels/email/verification")
    code = fakes["email"].verification_code()
    from pfm.common.clock import get_clock

    set_now(get_clock().now().replace(hour=23))  # 15 minutes long gone
    late = call(owner_client, "put", "/me/channels/email/verification", {"code": code})
    assert late.status_code == 422 and "expired" in late.json()["detail"]


def test_telegram_binds_through_a_deep_link_and_never_shows_the_code(owner_client) -> None:
    from pfm.notifications.application import verification

    r = call(owner_client, "post", "/me/channels/telegram/verification")
    assert r.status_code == 202 and r.json()["method"] == "telegram_code"
    link = r.json()["deep_link"]
    assert link.startswith("https://t.me/")
    code = link.split("start=")[1]
    assert verification.bind_telegram_chat("wrong", "555") is False
    assert verification.bind_telegram_chat(code, "123456789") is True
    row = next(
        c
        for c in call(owner_client, "get", "/me/notification-settings").json()["channels"]
        if c["channel"] == "telegram"
    )
    assert row["verified"] and "123456789" not in str(row)
    assert verification.bind_telegram_chat(code, "123456789") is False  # single use


def test_web_push_subscription_is_stored_and_verifiable(owner_client, fakes) -> None:
    sub = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k1", "auth": "k2"}}
    r = call(owner_client, "put", "/me/web-push-subscription", sub)
    assert r.status_code == 204
    started = call(owner_client, "post", "/me/channels/web_push/verification")
    assert started.status_code == 202 and started.json()["method"] == "push_test"
    code = fakes["web_push"].verification_code()
    done = call(owner_client, "put", "/me/channels/web_push/verification", {"code": code})
    assert done.json()["verified"]
    assert (
        call(owner_client, "put", "/me/web-push-subscription", {"endpoint": 1}).status_code == 400
    )


def test_alert_type_filter_and_amount_opt_in_are_saved(owner_client) -> None:
    r = call(
        owner_client,
        "patch",
        "/me/channels/email",
        {"include_amounts": True, "alert_types": ["overdue"]},
    )
    assert r.status_code == 200
    assert r.json()["include_amounts"] is True
    assert r.json()["alert_types"] == ["overdue"]
    bad = call(owner_client, "patch", "/me/channels/email", {"alert_types": ["nonsense"]})
    assert bad.status_code == 400
    assert (
        call(owner_client, "patch", "/me/channels/nonsense", {"enabled": True}).status_code == 404
    )


def test_quiet_hours_update(owner_client) -> None:
    r = call(
        owner_client,
        "patch",
        "/me/notification-settings",
        {"quiet_start": "23:00", "quiet_end": "06:30"},
    )
    assert r.status_code == 200 and (r.json()["quiet_start"], r.json()["quiet_end"]) == (
        "23:00",
        "06:30",
    )
    assert (
        call(
            owner_client, "patch", "/me/notification-settings", {"quiet_start": "late"}
        ).status_code
        == 422
    )


def test_inbox_lists_marks_read_and_each_member_sees_only_their_own(
    owner_client, member, member_id
) -> None:
    other_client, membership = member
    publish.notify_in_app_once(member_id, "t:1", "Hello", "Body", "/alerts", at("2026-11-30"))
    publish.notify_in_app_once(
        membership.person_id, "t:2", "Other", "Body", "/alerts", at("2026-11-30")
    )
    assert not publish.notify_in_app_once(
        member_id, "t:1", "Hello", "Body", "/alerts", at("2026-11-30")
    )
    mine = call(owner_client, "get", "/me/alerts").json()["items"]
    assert [n["title"] for n in mine] == ["Hello"]
    assert [n["title"] for n in call(other_client, "get", "/me/alerts").json()["items"]] == [
        "Other"
    ]
    read = call(owner_client, "post", f"/me/alerts/{mine[0]['id']}/read")
    assert read.status_code in (200, 204)
    assert call(owner_client, "get", "/me/alerts", {"unread": "true"}).json()["items"] == []
    assert call(other_client, "post", f"/me/alerts/{mine[0]['id']}/read").status_code == 404
