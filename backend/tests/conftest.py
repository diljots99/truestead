"""Test database and household fixtures (T011).

Database: TEST_DATABASE_URL (or DATABASE_URL) if set, for example the embedded server from
tools/dev_postgres.py; otherwise a PostgreSQL 17 container via Testcontainers (CI).
Tests run as the restricted application role `pfm_app`, so RLS and privilege rules apply exactly
as in production. Migrations and grants run as the owner role first.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import os
from collections.abc import Iterator
from typing import Any

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from hypothesis import HealthCheck
from hypothesis import settings as hypothesis_settings
from rest_framework.test import APIClient

from pfm.common import clock as clock_module
from pfm.common import tenancy
from pfm.common.clock import FixedClock

_container: Any = None

# Parallel runs stall a first draw now and then; that is load, not a defect in the property.
hypothesis_settings.register_profile(
    "tests", suppress_health_check=[HealthCheck.too_slow], deadline=None
)
hypothesis_settings.load_profile("tests")


@pytest.fixture(autouse=True)
def _fast_password_hashing(settings: Any) -> None:
    """Hash test passwords with MD5: the production hasher costs ~0.4 s per user, per test."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def pytest_configure(config: pytest.Config) -> None:
    global _container
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        from testcontainers.postgres import PostgresContainer

        _container = PostgresContainer("postgres:17-alpine", driver=None)
        _container.start()
        url = _container.get_connection_url()
    from django.db import connections

    from config.settings import database_from_url

    settings.DATABASES["default"] = database_from_url(url)
    # Django may already have read the database settings; make it read them again.
    connections.settings = connections.configure_settings(settings.DATABASES)
    with contextlib.suppress(AttributeError):  # no connection object created yet
        del connections["default"]


def pytest_unconfigure(config: pytest.Config) -> None:
    if _container is not None:
        _container.stop()


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: None, django_db_blocker: Any) -> None:
    with django_db_blocker.unblock():
        call_command("db_grants", verbosity=0)
        with connection.cursor() as cursor:
            cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")


@pytest.fixture
def as_owner_role() -> Iterator[None]:
    """Run as the migration/owner role, as operators do for maintenance commands."""
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
    yield
    with connection.cursor() as cursor:
        cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")


@pytest.fixture(autouse=True)
def _keep_statement_registries() -> Iterator[None]:
    """Modules register statement kinds and readers once, at start-up. Some tests empty these
    registries, so put them back or every later test that needs one fails."""
    from pfm.ingestion.application import kinds, readers

    saved_kinds = dict(kinds._kinds)
    saved_readers = list(readers._extra_builtins)
    yield
    kinds._kinds.clear()
    kinds._kinds.update(saved_kinds)
    readers._extra_builtins[:] = saved_readers


@pytest.fixture(autouse=True)
def _test_master_key(settings: Any) -> None:
    """A fixed test-only master key (Django switches DEBUG off under test)."""
    settings.DOCUMENT_MASTER_KEY = "dGVzdC1vbmx5LW1hc3Rlci1rZXktMzItYnl0ZXMtISE"
    settings.DOCUMENT_SEARCH_KEY = "dGVzdC1vbmx5LXNlYXJjaC1rZXktMzItYnl0ZXMhISE"


@pytest.fixture(autouse=True)
def _memory_object_store() -> Iterator[Any]:
    """Documents go to an in-memory store unless a test asks for real S3-compatible storage."""
    from pfm.documents.infrastructure.storage import MemoryObjectStore, set_store

    store = MemoryObjectStore()
    set_store(store)
    yield store
    set_store(None)


@pytest.fixture(autouse=True)
def fake_scanner() -> Iterator[Any]:
    """Uploads are scanned by a fake (clean unless the EICAR string is present)."""
    from pfm.documents.infrastructure.scanner import FakeScanner, set_scanner

    scanner = FakeScanner()
    set_scanner(scanner)
    yield scanner
    set_scanner(None)


@pytest.fixture(autouse=True)
def _reset_context() -> Iterator[None]:
    yield
    tenancy._current_tenant.set(None)
    clock_module.set_clock(clock_module.SystemClock())


TODAY = dt.date(2026, 11, 30)


@pytest.fixture
def fixed_clock() -> FixedClock:
    """Household 'today' is 30 Nov 2026 (noon IST)."""
    c = FixedClock(dt.datetime(2026, 11, 30, 6, 30, tzinfo=dt.UTC))
    clock_module.set_clock(c)
    return c


def make_user(email: str) -> Any:
    return get_user_model().objects.create_user(
        username=email, email=email, password="test-only-pw-1"
    )


@pytest.fixture
def household(db: None, fixed_clock: FixedClock) -> Any:
    """A household with an owner, active in the tenant context (system accounts bootstrapped)."""
    from pfm.identity.application.membership import create_household

    owner = make_user("owner@example.test")
    tenant = create_household("Sample household", owner, "Owner")
    tenancy.activate_tenant(tenant.id)
    return {"tenant": tenant, "owner": owner}


@pytest.fixture
def other_household(db: None, fixed_clock: FixedClock) -> Any:
    from pfm.identity.application.membership import create_household

    owner = make_user("other@example.test")
    tenant = create_household("Other household", owner, "Other owner")
    return {"tenant": tenant, "owner": owner}


@pytest.fixture
def owner_client(household: Any) -> APIClient:
    client = APIClient()
    client.force_authenticate(household["owner"])
    return client


@pytest.fixture
def accounts(household: Any) -> dict[str, Any]:
    """HDFC Savings (asset) and ICICI Card (liability) plus the system accounts."""
    from pfm.ledger.infrastructure.models import LedgerAccount

    hdfc = LedgerAccount.objects.create(code="HDFC-SAV", name="HDFC Savings", type="asset")
    icici = LedgerAccount.objects.create(code="ICICI-CARD", name="ICICI Card", type="liability")
    return {
        "hdfc": hdfc,
        "icici": icici,
        "expenses": LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES"),
        "income": LedgerAccount.objects.get(code="SYS-HOUSEHOLD-INCOME"),
        "equity": LedgerAccount.objects.get(code="SYS-OPENING-EQUITY"),
    }


@pytest.fixture
def member(household: Any, accounts: dict[str, Any]) -> tuple[APIClient, Any]:
    """A member who holds ICICI Card only."""
    from pfm.identity.application.membership import add_member
    from pfm.ledger.infrastructure.models import LedgerAccountParty

    user = make_user("member@example.test")
    membership = add_member(user, "Member")
    LedgerAccountParty.objects.create(
        ledger_account=accounts["icici"], person_id=membership.person_id, relation="holder"
    )
    client = APIClient()
    client.force_authenticate(user)
    return client, membership


@pytest.fixture(scope="session")
def f09() -> dict[str, bytes]:
    """The synthetic F09 fixture set, built in memory from a fixed seed (research R20)."""
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tests/fixtures/anonymised/f09/generate.py"
    spec = importlib.util.spec_from_file_location("f09_generate", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_all()  # type: ignore[no-any-return]
