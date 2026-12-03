"""Last branches: scans never auto-post, a refused auto-post, alert resolution by API."""

from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.ingestion.application import (
    collection,
    layouts,
    mailboxes,
    pipeline,
    posting,
    readers,
    review,
)
from pfm.ingestion.infrastructure.mail.fake import FakeMailbox
from pfm.ingestion.infrastructure.mail.port import MailItem, MessageRef, parse_message
from pfm.ingestion.infrastructure.models import Import
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def test_a_scanned_statement_is_never_auto_posted(
    submit: Any, hdfc: Any, actor: Any, monkeypatch: Any
) -> None:
    posting.post_import(submit(gen.statement(KEY)).imp.id, actor, AUDIT)  # not the first statement
    real = layouts.to_layout
    monkeypatch.setattr(
        layouts, "to_layout", lambda doc: dataclasses.replace(real(doc), scanned=True)
    )
    nov = gen.statement(
        KEY,
        start=dt.date(2026, 11, 1),
        end=dt.date(2026, 11, 30),
        opening=str(gen.statement(KEY).closing),
    )
    imp = submit(nov, "nov.pdf").imp
    assert imp.state == "needs_review"
    ready = review.confirm(imp.id, "scanned_uncertain", actor, AUDIT)
    assert ready.state == "ready" and not pipeline.auto_post_allowed(ready)


def test_auto_post_swallows_a_refused_post(
    submit: Any, hdfc: Any, actor: Any, monkeypatch: Any
) -> None:
    posting.post_import(submit(gen.statement(KEY)).imp.id, actor, AUDIT)
    nov = gen.statement(
        KEY,
        start=dt.date(2026, 11, 1),
        end=dt.date(2026, 11, 30),
        opening=str(gen.statement(KEY).closing),
    )
    monkeypatch.setattr(
        posting, "post_import", lambda *a, **k: (_ for _ in ()).throw(Problem("refused"))
    )
    from pfm.ingestion.application import intake

    imp = intake.create_import(gen.render_pdf(nov), "nov.pdf", AUDIT).imp
    pipeline.read_import(imp.id, AUDIT)
    assert Import.objects.get(id=imp.id).state == "ready"
    assert posting.auto_post(imp.id, actor).state == "ready"


def test_a_reader_version_that_does_not_exist_and_a_sample_that_breaks(
    submit: Any, hdfc: Any
) -> None:
    good = submit(gen.statement(KEY)).imp
    d = copy.deepcopy(gen.definition(KEY))
    d["key"] = "mine.pdf"
    readers.submit(d, [good.id], "owner", AUDIT)
    assert readers.definition_of("mine.pdf", 9) is None
    bad = gen.statement(KEY, last4="9999")
    bad.rows[2]["balance"] += 1
    broken = submit(bad, "bad.pdf").imp
    result = readers.check_sample(d, broken.id)
    assert not result.passed and "breaks at line" in (result.first_failure or "")


def test_the_same_alert_twice_and_a_resolution_over_the_api(
    owner_client: Any, hdfc: Any, actor: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    out = mailboxes.connect(
        actor,
        AUDIT,
        provider="imap",
        address="o@example.test",
        credential_kind="app_password",
        credential="pw",
        start_date=dt.date(2026, 10, 1),
        imap_host="h",
        senders=[
            {
                "sender_address": "alerts@hdfcbank.test",
                "institution_code": "HDFC",
                "accepts": "alerts",
            }
        ],
    )
    raw = gen.alert_eml(
        gen.alert_text("77.00", date="03-10-2026", rrn="777777777777"), "alerts@hdfcbank.test"
    )
    parsed = parse_message(raw, "a1")
    when = dt.datetime(2026, 10, 3, tzinfo=dt.UTC)
    box = FakeMailbox(
        items=[
            MailItem(
                MessageRef("a1", "alerts@hdfcbank.test", when), parsed.body_text, (), True, raw
            ),
            MailItem(
                MessageRef("a2", "alerts@hdfcbank.test", when), parsed.body_text, (), True, raw
            ),
        ]
    )
    mailboxes.set_client_factory(lambda m, s: box)
    try:
        made = collection.collect_and_process(uuid.UUID(out["id"]), AUDIT, actor)
    finally:
        mailboxes.set_client_factory(None)
    assert len(made) == 1 and made[0].state == "posted"  # the second copy is the same document
    first = owner_client.post(
        "/api/v1/imports",
        {
            "file": __import__("django.core.files.uploadedfile", fromlist=["x"]).SimpleUploadedFile(
                "s.pdf", gen.render_pdf(gen.statement(KEY)), content_type="application/pdf"
            )
        },
        format="multipart",
    ).json()["import"]
    owner_client.post(
        f"/api/v1/imports/{first['id']}/post", {}, format="json", HTTP_IDEMPOTENCY_KEY="x-1"
    )
    found = owner_client.get("/api/v1/alerts/discrepancies").json()
    assert len(found) == 1
    resolved = owner_client.post(
        f"/api/v1/alerts/discrepancies/{found[0]['line_id']}/resolve",
        {"resolution": "keep"},
        format="json",
    )
    assert resolved.status_code == 200 and resolved.json() == []
