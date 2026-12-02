"""Fixtures for ingestion tests: synthetic statements stored in the vault, accounts to post to."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from tests.unit.ingestion.samples import gen

AUDIT = AuditActor("user", "test-user", "api", "")


@pytest.fixture
def store_pdf(household: Any) -> Any:
    def make(statement: Any, name: str = "statement.pdf", **kw: Any) -> Any:
        from pfm.documents.application import services

        data = gen.render_pdf(statement, **kw)
        return services.store(data, name, AUDIT, source="ingestion").document

    return make


from tests.integration.accounts.conftest import folks, payload, post  # noqa: E402,F401


@pytest.fixture
def make_account(owner_client: Any, folks: Any) -> Any:  # noqa: F811
    def go(**overrides: Any) -> dict[str, Any]:
        response = post(owner_client, "/financial-accounts", payload(folks, **overrides))
        assert response.status_code == 201, response.json()
        return response.json()  # type: ignore[no-any-return]

    return go


@pytest.fixture
def hdfc(make_account: Any) -> dict[str, Any]:
    return make_account(nickname="HDFC Savings", institution_code="HDFC", last4="1234")


@pytest.fixture
def actor(household: Any) -> Any:
    from pfm.identity.application.membership import actor_for

    return actor_for(household["owner"].pk)


@pytest.fixture
def submit(household: Any, actor: Any, settings: Any) -> Any:
    settings.CELERY_TASK_ALWAYS_EAGER = True

    def go(statement: Any, name: str = "statement.pdf", **kw: Any) -> Any:
        from pfm.ingestion.application import intake

        return intake.submit(
            actor, AUDIT, gen.render_pdf(statement, **kw.pop("render", {})), name, **kw
        )

    return go
