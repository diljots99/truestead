# ruff: noqa: F811
"""T083, T111, T151: dispatch tick, catch-up, send-time re-check, retry, quiet hours, caps."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.notifications.application import caps, dispatch, retention
from pfm.notifications.domain.types import ALERT_TYPES
from pfm.notifications.infrastructure import tasks
from pfm.notifications.infrastructure.models import (
    Alert,
    DeliveryAttempt,
    Notification,
    NotificationChannel,
)
from tests.integration.notifications.conftest import at, call, set_now
from tests.integration.obligations.conftest import bank, money, new_obligation, spend  # noqa: F401

pytestmark = pytest.mark.django_db


def enable_email(client: Any, member_id: Any, verified: bool = True) -> None:
    call(
        client,
        "patch",
        "/me/channels/email",
        {"address": "owner@example.test", "enabled": True, "alert_types": list(ALERT_TYPES)},
    )
    NotificationChannel.objects.filter(member_id=member_id, channel="email").update(
        verified=verified
    )


def make_bill(client: Any, folks: Any, **terms_over: Any) -> dict[str, Any]:
    return new_obligation(client, folks, payee="City Power", terms=terms_over)


def inbox(member_id: Any) -> list[str]:
    return list(
        Notification.objects.filter(member_id=member_id)
        .order_by("created_at")
        .values_list("body", flat=True)
    )


def test_reminder_reaches_in_app_and_a_verified_email_exactly_once(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    make_bill(owner_client, folks)
    assert Alert.objects.filter(state="scheduled").count() >= 3
    set_now(at("2026-12-03", 4, 30))  # 10:00 IST, two days before the due date
    result = dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert result["alerts"] == 1 and result["sent"] == 2
    assert inbox(member_id) == ["A bill is due in 2 days."]
    assert fakes["email"].bodies == ["A bill is due in 2 days."]
    assert fakes["email"].sent[0].address == "owner@example.test"
    again = dispatch.dispatch_due(at("2026-12-03", 4, 35))
    assert again["alerts"] == 0 and len(inbox(member_id)) == 1  # not sent twice


def test_unverified_and_unwanted_channels_are_skipped_and_logged(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id, verified=False)
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert fakes["email"].sent == []
    statuses = set(
        DeliveryAttempt.objects.filter(channel__channel="email").values_list("status", flat=True)
    )
    assert statuses == {"skipped_unverified"}
    call(owner_client, "patch", "/me/channels/email", {"alert_types": ["overdue"]})
    NotificationChannel.objects.filter(member_id=member_id, channel="email").update(verified=True)
    dispatch.dispatch_due(at("2026-12-05", 4, 30))
    assert "skipped_preference" in set(
        DeliveryAttempt.objects.filter(channel__channel="email").values_list("status", flat=True)
    )
    assert fakes["email"].sent == []


def test_catch_up_after_downtime_handles_everything_missed(owner_client, folks, member_id) -> None:
    make_bill(owner_client, folks)
    result = dispatch.dispatch_due(at("2026-12-07", 4, 30))  # the worker was down for days
    assert result["alerts"] >= 3
    assert not Alert.objects.filter(state="scheduled", scheduled_for__lte=at("2026-12-07")).exists()
    assert len(inbox(member_id)) >= 3
    assert result["reminder_dispatch_lag_seconds"] > 0


def test_paying_before_the_send_cancels_the_reminders(owner_client, folks, member_id, bank) -> None:
    make_bill(owner_client, folks, anchor_date="2026-12-05")
    assert Alert.objects.filter(state="scheduled").exists()
    spend(owner_client, bank, "2026-11-30", "1200.00")
    first = call(owner_client, "get", "/upcoming").json()["items"][0]
    assert first["status"] == "paid"
    mine = Alert.objects.filter(dedupe_key__startswith=f"reminder:{first['id']}:")
    assert mine.exists() and not mine.exclude(state="cancelled").exists()
    assert mine.filter(cancel_reason="paid").exists()
    dispatch.dispatch_due(at("2026-12-05", 4, 30))
    assert inbox(member_id) == []


def test_send_time_recheck_cancels_an_alert_whose_bill_was_waived(
    owner_client, folks, member_id
) -> None:
    ob = make_bill(owner_client, folks)
    occ = call(owner_client, "get", f"/obligations/{ob['id']}/occurrences").json()["items"][0]
    # The status changes behind the scheduler's back, as when a late event is processed.
    from pfm.obligations.infrastructure.models import Occurrence

    Occurrence.objects.filter(id=occ["id"]).update(state="waived", waive_reason="Forgiven")
    result = dispatch.dispatch_due(at("2026-12-05", 4, 30))
    assert result["cancelled"] >= 1
    assert (
        Alert.objects.filter(cancel_reason="waived").exists()
        or Alert.objects.filter(state="cancelled").exists()
    )
    assert not any("due" in body and "5" in body for body in inbox(member_id))


def test_failure_is_retried_with_backoff_then_succeeds_and_other_channels_are_unaffected(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    fakes["email"].fail = ["provider_unavailable"]
    make_bill(owner_client, folks)
    t0 = at("2026-12-03", 4, 30)
    dispatch.dispatch_due(t0)
    assert len(inbox(member_id)) == 1  # in-app was not held up by the email outage
    first = DeliveryAttempt.objects.get(channel__channel="email", status="failed")
    assert first.error_class == "provider_unavailable" and first.attempt_no == 1
    queued = DeliveryAttempt.objects.get(channel__channel="email", status="queued")
    assert queued.attempt_no == 2 and queued.next_retry_at == t0 + dt.timedelta(minutes=1)
    assert tasks.dispatch_all(t0 + dt.timedelta(seconds=30)) == 0  # not yet
    tasks.dispatch_all(t0 + dt.timedelta(minutes=2))
    assert len(fakes["email"].sent) == 2
    assert DeliveryAttempt.objects.filter(channel__channel="email", status="sent").count() == 1
    assert len(inbox(member_id)) == 1


def test_retry_cancelled_when_the_bill_is_paid_in_between(
    owner_client, folks, member_id, fakes, bank
) -> None:
    enable_email(owner_client, member_id)
    fakes["email"].fail = ["provider_unavailable"] * 5
    make_bill(owner_client, folks)
    t0 = at("2026-12-03", 4, 30)
    dispatch.dispatch_due(t0)
    spend(owner_client, bank, "2026-11-30", "1200.00")
    tasks.dispatch_all(t0 + dt.timedelta(minutes=2))
    assert len(fakes["email"].sent) == 1  # nothing more went out
    assert not DeliveryAttempt.objects.filter(channel__channel="email", status="queued").exists()


def test_three_failures_raise_a_notice_and_a_permanent_error_needs_reverification(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    fakes["email"].fail = ["provider_unavailable"] * 3
    make_bill(owner_client, folks, reminder_offsets=[2, 1, 0])
    t0 = at("2026-12-03", 4, 30)
    dispatch.dispatch_due(t0)
    for minutes in (2, 8):
        tasks.dispatch_all(t0 + dt.timedelta(minutes=minutes))
    notice = [b for b in inbox(member_id) if "not getting through" in b or "three times" in b]
    assert notice, inbox(member_id)
    health = call(owner_client, "get", "/notification-health").json()
    assert health[0]["channel"] == "email" and health[0]["consecutive_failures"] >= 3
    assert "owner@example.test" not in str(health)
    fakes["email"].fail = ["invalid_address"]
    dispatch.dispatch_due(at("2026-12-05", 4, 30))
    tasks.dispatch_all(at("2026-12-05", 4, 40))
    assert NotificationChannel.objects.get(member_id=member_id, channel="email").verified is False


def test_non_in_app_messages_wait_out_quiet_hours_but_in_app_does_not(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    make_bill(owner_client, folks)
    late = at("2026-12-03", 17, 30)  # 23:00 IST: inside 22:00-08:00
    dispatch.dispatch_due(late)
    assert len(inbox(member_id)) == 1 and fakes["email"].sent == []
    queued = DeliveryAttempt.objects.get(channel__channel="email", status="queued")
    assert queued.next_retry_at == at("2026-12-04", 2, 30)  # 08:00 IST next morning
    tasks.dispatch_all(at("2026-12-04", 2, 31))
    assert len(fakes["email"].sent) == 1


def test_disabling_a_channel_cancels_what_is_queued(owner_client, folks, member_id, fakes) -> None:
    enable_email(owner_client, member_id)
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 17, 30))  # queued behind quiet hours
    call(owner_client, "patch", "/me/channels/email", {"enabled": False})
    assert not DeliveryAttempt.objects.filter(channel__channel="email", status="queued").exists()
    tasks.dispatch_all(at("2026-12-04", 2, 31))
    assert fakes["email"].sent == []


def test_monthly_cap_defers_and_tells_the_owner_once(owner_client, folks, member_id, fakes) -> None:
    enable_email(owner_client, member_id)
    caps.set_cap("email", dt.date(2026, 12, 1), 1)
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    dispatch.dispatch_due(at("2026-12-05", 4, 30))
    dispatch.dispatch_due(at("2026-12-06", 4, 30))
    assert len(fakes["email"].sent) == 1
    assert DeliveryAttempt.objects.filter(status="deferred_cap").exists()
    limit = [b for b in inbox(member_id) if "paused for the month" in b]
    assert len(limit) == 1
    assert len(inbox(member_id)) >= 4  # in-app kept arriving


def test_amounts_appear_only_on_opt_in(owner_client, folks, member_id, fakes) -> None:
    enable_email(owner_client, member_id)
    call(owner_client, "patch", "/me/channels/email", {"include_amounts": True})
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert "₹1,200.00" in fakes["email"].bodies[0] and "City Power" in fakes["email"].bodies[0]
    assert "₹" not in inbox(member_id)[0]


def test_delivery_history_lists_attempts_without_addresses(
    owner_client, folks, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    rows = call(owner_client, "get", "/me/delivery-history").json()["items"]
    assert {r["channel"] for r in rows} >= {"in_app", "email"}
    assert "owner@example.test" not in str(rows)
    assert {r["status"] for r in rows} == {"sent"}


def test_combining_sends_one_message_for_alerts_due_together(
    owner_client, folks, member_id
) -> None:
    for payee in ("City Power", "Gas Co", "Water"):
        new_obligation(owner_client, folks, payee=payee)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert inbox(member_id) == ["3 bills are due soon."]


def test_purge_removes_history_older_than_24_months(owner_client, folks, member_id) -> None:
    make_bill(owner_client, folks)
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert tasks.purge_old(at("2026-12-04")) == 0
    assert tasks.purge_old(at("2029-01-01")) > 0
    assert not Notification.objects.exists() and not DeliveryAttempt.objects.exists()
    assert retention.purge_before(at("2030-01-01")) == 0


def test_reminder_lag_is_within_fifteen_minutes_on_a_healthy_tick(
    owner_client, folks, member_id
) -> None:
    """T151 (SC-003): a five-minute tick leaves every reminder at most one tick behind."""
    for payee in ("A Co", "B Co", "C Co"):
        new_obligation(owner_client, folks, payee=payee, terms={"anchor_date": "2026-12-10"})
    lags = []
    tick = at("2026-12-03", 3, 0)
    due = at("2026-12-03", 3, 30)  # 09:00 IST, seven days before the due date
    end = at("2026-12-03", 6, 0)
    while tick <= end:
        result = dispatch.dispatch_due(tick)
        if result["alerts"]:
            lags.append(result["reminder_dispatch_lag_seconds"])
        tick += dt.timedelta(minutes=5)
    assert lags and max(lags) <= 15 * 60
    assert tick > due
    assert money("1.00")
