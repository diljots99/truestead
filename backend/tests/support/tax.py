"""Fixtures for the tax integration tests: fake ports bound, an approved synthetic rule set, the
household owner's person id and an owner API client."""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import actor_for
from pfm.tax.application import ports as tax_ports
from pfm.tax.application import rulesets
from tests.unit.tax.fakes import make_ports

FIXTURE = (
    Path(__file__).resolve().parents[3] / "tests/fixtures/anonymised/f14/rule_set_synthetic.json"
)
FY = 2090  # the synthetic rule set's financial year (invented, never a real year)


def synthetic() -> dict[str, Any]:
    return copy.deepcopy(json.loads(FIXTURE.read_text("utf-8")))


@pytest.fixture
def person(household: Any) -> Any:
    return actor_for(household["owner"].pk).person_id


@pytest.fixture
def fakes(household: Any, person: Any) -> Iterator[Any]:
    ports = make_ports(person)
    tax_ports.set_ports(ports)
    yield ports
    tax_ports.set_ports(None)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


def publish(household: Any, content: dict[str, Any] | None = None, approve: bool = True) -> Any:
    actor = actor_for(household["owner"].pk)
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    content = content or synthetic()
    draft = rulesets.submit_draft(actor, audit, content["assessment_year"], content)
    assert draft.status == "checked_passed", draft.check_report
    return rulesets.approve(actor, audit, draft, "test") if approve else draft


@pytest.fixture
def approved(household: Any) -> Any:
    return publish(household)


@pytest.fixture
def tax_client(household: Any) -> APIClient:
    client = APIClient()
    client.force_authenticate(household["owner"])
    return client
