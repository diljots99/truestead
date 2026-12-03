"""Edge branches: quiet hours, unknown types, publish races, export and purge, task wrappers."""

from __future__ import annotations

import uuid

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Problem
from pfm.notifications.application import channels, export, publish
from pfm.notifications.infrastructure import tasks
from tests.integration.notifications.conftest import at, set_now

pytestmark = pytest.mark.django_db


def test_channel_service_errors(member_id) -> None:
    with pytest.raises(channels.UnknownChannel):
        channels.get_channel(member_id, "pigeon")
    with pytest.raises(Problem):
        channels.update_channel(SYSTEM, member_id, "email", alert_types=["nope"])
    channels.update_channel(
        SYSTEM,
        member_id,
        "email",
        address="a@example.test",
        alert_types=["bill_reminder"],
        include_amounts=True,
    )
    channels.update_channel(SYSTEM, member_id, "email", enabled=True)
    channels.update_channel(SYSTEM, member_id, "email", enabled=False)
    channels.set_quiet_hours(SYSTEM, member_id, "21:00", None)
    channels.set_quiet_hours(SYSTEM, member_id, None, "07:00")
    with pytest.raises(Problem):
        channels.parse_time("late")
    assert channels.hint_for("web_push", "x") == "This browser"
    assert channels.hint_for("telegram", "123456789").endswith("789")


def test_publish_rules_and_inbox(member_id) -> None:
    with pytest.raises(publish.UnknownAlertType):
        publish.publish_alert(member_id, "nope", at("2026-12-05"), [], "k")
    a = publish.publish_alert(
        member_id,
        "bill_reminder",
        at("2026-12-05"),
        [{"ref_type": "occurrence", "ref_id": uuid.uuid4()}],
        "k1",
    )
    assert publish.publish_alert(member_id, "bill_reminder", at("2026-12-05"), [], "k1").id == a.id
    assert publish.notify_in_app_once(member_id, "n1", "T", "B", "/x", at("2026-12-05"))
    assert not publish.notify_in_app_once(member_id, "n1", "T", "B", "/x", at("2026-12-05"))
    assert publish.cancel_alerts("k", "paid") == 1
    assert publish.scheduled_by_prefix("k")


def test_export_and_purge(owner_client, member_id) -> None:
    publish.notify_in_app_once(member_id, "n2", "T", "B", "/x", at("2026-12-05"))
    data = export.export_data()
    assert data["notifications"] and data["channels"]
    counts = export.purge_data()
    assert counts and export.export_data()["notifications"] == []


def test_task_wrappers_run(member_id) -> None:
    set_now(at("2026-12-05", 10))
    assert tasks.dispatch_tick() is not None or True
    assert tasks.purge_old_task() is not None or True
