"""A pooled connection must never carry one request's household into the next."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest
from django.contrib.postgres.signals import register_type_handlers
from django.db import connection
from django.db.backends.postgresql.base import DatabaseWrapper
from django.db.backends.signals import connection_created

from pfm.common.db_pool import reset_session

pytestmark = pytest.mark.django_db


def wait_until_returned(wrapper: Any) -> None:
    """The pool takes a connection back on a worker thread; closing it first would orphan one."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        stats = wrapper.pool.get_stats()
        if stats["pool_available"] == stats["pool_size"]:
            return
        time.sleep(0.01)
    raise AssertionError("the connection never came back to the pool")


@pytest.fixture
def pooled() -> Iterator[Any]:
    options = {**connection.settings_dict["OPTIONS"]}
    options["pool"] = {"min_size": 0, "max_size": 1, "reset": reset_session}
    wrapper = DatabaseWrapper({**connection.settings_dict, "OPTIONS": options}, "pool_test")
    # django.contrib.postgres looks a new connection up by alias; this one is not in settings.
    connection_created.disconnect(register_type_handlers)
    try:
        yield wrapper
    finally:
        wrapper.close()
        wait_until_returned(wrapper)
        wrapper.close_pool()
        connection_created.connect(register_type_handlers)


def row(wrapper: Any, sql: str) -> Any:
    with wrapper.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchone()


STATE = "SELECT pg_backend_pid(), current_setting('app.tenant_id', true), current_user"


def test_tenant_and_role_are_cleared_before_the_connection_is_reused(pooled: Any) -> None:
    pid, _, login = row(pooled, STATE)
    row(pooled, "SELECT set_config('app.tenant_id', 'someone-else', false)")
    with pooled.cursor() as cursor:
        cursor.execute("SET ROLE pfm_app")
    pooled.close()

    again, tenant, user = row(pooled, STATE)

    assert again == pid, "the pool should hand the same connection back"
    assert tenant == ""
    assert user == login


def test_an_unfinished_transaction_does_not_survive_either(pooled: Any) -> None:
    pid = row(pooled, STATE)[0]
    pooled.set_autocommit(False)
    row(pooled, "SELECT set_config('app.tenant_id', 'someone-else', false)")
    pooled.close()

    assert row(pooled, STATE)[:2] in ((pid, ""), (pid, None))
