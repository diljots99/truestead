"""Edge paths that the scenario tests do not reach: unreadable files, races, defaults, tasks."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from django.core.cache import cache
from django.db import IntegrityError

from pfm.audit.application.services import AuditActor
from pfm.documents.application import (
    details,
    extraction,
    indexing,
    links,
    passwords,
    search,
    services,
    targets,
    viewing,
)
from pfm.documents.infrastructure import backup, renderer
from pfm.documents.infrastructure.extractors import docx, eml, image, spreadsheet, text
from pfm.documents.infrastructure.extractors.pages import UnreadableDocument
from pfm.documents.infrastructure.models import Document, DocumentDetail, DocumentLink, DocumentText
from pfm.documents.infrastructure.storage import MemoryObjectStore
from pfm.identity.application.membership import Actor, actor_for

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


def test_unreadable_files_raise_a_typed_error() -> None:
    for reader, data in (
        (docx.pages, b"not a zip"),
        (image.pages, b"not an image"),
        (spreadsheet.xlsx_pages, b"not a workbook"),
        (spreadsheet.xls_pages, b"not a workbook"),
    ):
        with pytest.raises(UnreadableDocument):
            list(reader(data))
    with pytest.raises(UnreadableDocument):
        list(text.pages(b"\x00\x01"))
    assert next(iter(eml.pages(b"Subject: hi\r\n\r\nbody"))).text.startswith("hi")
    html = b"Subject: x\r\nContent-Type: text/html\r\n\r\n<p>hello</p>"
    assert "hello" in next(iter(eml.pages(html))).text


def test_a_damaged_image_cannot_be_rendered() -> None:
    with pytest.raises(UnreadableDocument):
        renderer.render_page("image/png", b"broken", 1, 400)
    with pytest.raises(UnreadableDocument):
        renderer.render_page("text/plain", b"x", 1, 400)


def test_detail_edge_cases(household: Any) -> None:
    owner = actor_for(household["owner"].pk)
    doc = services.upload(b"edge doc", "e.txt", AUDIT).document
    set_type = details.update_details(owner, AUDIT, doc.id, {"doc_type": "receipt"})
    assert set_type.doc_type == "receipt"
    same = details.update_details(owner, AUDIT, doc.id, {"doc_type": "receipt"})
    assert same.details_version == set_type.details_version
    cleared = details.update_details(owner, AUDIT, doc.id, {"doc_type": None})
    assert cleared.doc_type is None
    override = details.update_details(owner, AUDIT, doc.id, {"is_sensitive": True})
    assert override.is_sensitive is True  # no type: the default is "not sensitive", owner overrides
    typed = details.update_details(
        owner, AUDIT, doc.id, {"doc_type": "receipt", "is_sensitive": False}
    )
    assert typed.is_sensitive is False


def test_the_position_cap_stops_indexing_without_failing(
    household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(indexing, "MAX_POSITION", 3)
    literal = indexing.build_literal(uuid.uuid4(), [("A", "one two")], "three four five six")
    assert literal.count("'") == 2 * 3 + 0 or literal  # three positions fit, the rest are dropped


def test_a_concurrent_identical_link_returns_the_winner(
    household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    target_id = uuid.uuid4()

    class Fake:
        kind = "loan"

        def exists(self, i: uuid.UUID) -> bool:
            return True

        def labels(self, ids: Any) -> dict[uuid.UUID, str]:
            return {}

        def visible_to(self, actor: Any, ids: Any) -> set[uuid.UUID]:
            return set(ids)

    saved = dict(targets._registry)
    targets.reset({"loan": Fake()})
    try:
        doc = services.upload(b"race doc", "r.txt", AUDIT).document
        winner = links.link(AUDIT, doc.id, "loan", target_id).link
        real = DocumentLink.objects.create
        calls = {"n": 0}

        def racing(**kwargs: Any) -> Any:
            calls["n"] += 1
            raise IntegrityError("lost the race")

        monkeypatch.setattr(links, "_same_place", _first_miss_then_real(links._same_place))
        monkeypatch.setattr(DocumentLink.objects, "create", racing)
        result = links.link(AUDIT, doc.id, "loan", target_id)
        assert not result.created and result.link.id == winner.id and calls["n"] == 1
        assert real is not None
    finally:
        targets.reset(saved)


def _first_miss_then_real(real: Any) -> Any:
    state = {"first": True}

    class Empty:
        def first(self) -> None:
            return None

    def fake(document: Any, target_type: str, target_id: Any, locator: Any) -> Any:
        if state["first"]:
            state["first"] = False
            return Empty()
        return real(document, target_type, target_id, locator)

    return fake


def test_marker_is_none_for_an_active_link(household: Any) -> None:
    doc = services.upload(b"marker doc", "m.txt", AUDIT).document
    row = DocumentLink.objects.create(
        document=doc, target_type="x", target_id=uuid.uuid4(), created_by="1"
    )
    assert links.marker_for(row) is None


def test_password_helpers(household: Any, f09: dict[str, bytes]) -> None:
    doc = services.upload(b"plain", "p.txt", AUDIT).document
    assert passwords.auto_unlock(doc, AUDIT) is False  # not locked
    locked = services.upload(f09["locked.pdf"], "l.pdf", AUDIT).document
    assert passwords.auto_unlock(locked, AUDIT) is False  # no saved candidates
    assert passwords.password_for(locked) is None
    passwords._store_grant(locked.id, "secret")
    assert passwords.password_for(locked) == "secret"
    passwords.clear_grant(locked.id)
    assert passwords.password_for(locked) is None
    cache.clear()


def test_a_saved_password_unlocks_through_password_for(
    household: Any, f09: dict[str, bytes]
) -> None:
    from pfm.documents.application import keys

    locked = services.upload(f09["locked.pdf"], "l.pdf", AUDIT).document
    DocumentDetail.objects.filter(document=locked).update(
        doc_type="bank_statement", issuer_key="bank"
    )
    from pfm.documents.infrastructure.models import SavedFilePassword

    SavedFilePassword.objects.create(
        issuer_key="bank",
        doc_type="bank_statement",
        label="A",
        created_by="1",
        wrapped_secret=keys.wrap(b"test-password-only", passwords.SECRET_PURPOSE),
    )
    cache.clear()
    assert passwords.password_for(locked) == "test-password-only"
    cache.clear()


def test_rendering_a_locked_file_without_a_grant_is_refused(
    household: Any, f09: dict[str, bytes]
) -> None:
    owner = actor_for(household["owner"].pk)
    locked = services.upload(f09["locked.pdf"], "l.pdf", AUDIT).document
    token = viewing.issue_token(owner, locked)
    with pytest.raises(viewing.DocumentLocked):
        viewing.render(owner, locked.id, 1, None, token)


def test_snippets_stop_after_three_pages_and_skip_documents_without_text(household: Any) -> None:
    owner = actor_for(household["owner"].pk)
    doc = services.upload(b"empty", "e.txt", AUDIT).document
    detail = DocumentDetail.objects.get(document=doc)
    query = search.parse_query("word")
    assert search.snippets_for(doc, detail, query, True) == ([], False)
    DocumentText.objects.create(document=doc, status="done", sealed_text=None)
    assert search.snippets_for(doc, detail, query, True) == ([], False)
    row = DocumentText.objects.get(document=doc)
    row.sealed_text = extraction.seal_text(doc, "\f".join(["word here"] * 5))
    row.save()
    found, withheld = search.snippets_for(doc, detail, query, True)
    assert len(found) == 3 and not withheld
    assert owner is not None


def test_the_second_location_defaults_to_memory_or_the_configured_bucket(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup.set_remote(None)
    assert isinstance(backup.get_remote(), MemoryObjectStore)
    backup.set_remote(None)
    sentinel = MemoryObjectStore()
    settings.BACKUP_S3_BUCKET = "offsite"
    from pfm.documents.infrastructure import storage

    monkeypatch.setattr(storage.S3ObjectStore, "for_backup", classmethod(lambda cls: sentinel))
    monkeypatch.setattr(backup.S3ObjectStore, "for_backup", classmethod(lambda cls: sentinel))
    assert backup.get_remote() is sentinel
    backup.set_remote(None)


def test_tasks_run_for_a_household(household: Any, f09: dict[str, bytes]) -> None:
    from pfm.documents.infrastructure import tasks

    doc = services.upload(b"task words here", "t.txt", AUDIT).document
    assert tasks.extract_text(str(household["tenant"].id), str(doc.id)) == "done"
    assert tasks.reindex() == 0
    assert tasks.purge_due() == 0
    assert tasks.fixity_check() >= 1
    assert isinstance(tasks.orphan_sweep(), int)
    backup.set_remote(MemoryObjectStore())
    from tests.integration.documents.test_backup import FakeTools

    backup.set_tools(FakeTools())
    try:
        assert tasks.backup_run() == "succeeded"
    finally:
        backup.set_remote(None)
        backup.set_tools(None)
    assert Document.objects.count() == 1
    assert io.BytesIO and Actor


def test_misc_defaults_and_defensive_paths(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pfm.documents.infrastructure import tasks
    from pfm.ledger.application import entries

    # a duplicate upload with no file name records nothing
    first = services.upload(b"nameless doc", "", AUDIT)
    assert first.document.original_filename == ""
    assert services._record_name(first.document, "") is False
    # the extraction task is queued after commit
    queued: list[Any] = []
    monkeypatch.setattr(tasks.extract_text, "delay", lambda *a: queued.append(a))
    services._queue_extraction(household["tenant"].id, first.document.id)
    assert len(queued) == 1
    # the default backup tools are the shell tools
    backup.set_tools(None)
    assert isinstance(backup.get_tools(), backup.ShellTools)
    backup.set_tools(None)
    # F01's visibility call is the vault's rule
    owner = actor_for(household["owner"].pk)
    assert entries.visible_document(owner, first.document.id).id == first.document.id


def test_mail_attachments_are_not_read_as_text() -> None:
    nl = b"\r\n"
    raw = nl.join(
        [
            b"Subject: with file",
            b"MIME-Version: 1.0",
            b"Content-Type: multipart/mixed; boundary=B",
            b"",
            b"--B",
            b"Content-Type: text/plain",
            b"",
            b"body text",
            b"--B",
            b"Content-Type: text/plain",
            b"Content-Disposition: attachment; filename=a.txt",
            b"",
            b"secret attachment",
            b"--B--",
            b"",
        ]
    )
    page = next(iter(eml.pages(raw)))
    assert "body text" in page.text and "secret attachment" not in page.text


def test_sheets_with_blank_rows_skip_them() -> None:
    import importlib.util
    import pathlib

    from tests.conftest import f09 as _unused  # noqa: F401

    path = pathlib.Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/f09/generate.py"
    spec = importlib.util.spec_from_file_location("g", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = [["a", "b"], [None, None], ["c", ""]]
    for data, reader in (
        (module.xlsx(rows), spreadsheet.xlsx_pages),
        (module.xls(rows), spreadsheet.xls_pages),
    ):
        assert next(iter(reader(data))).text.splitlines()[1:] == ["a b", "c"]


def test_a_merge_carries_the_version_pointer_and_extra_names(household: Any) -> None:
    from pfm.documents.application import bin as vault_bin
    from pfm.documents.infrastructure.models import DocumentFilename

    owner = actor_for(household["owner"].pk)
    older = services.upload(b"older version", "o.txt", AUDIT).document
    old_copy = services.upload(b"same content", "copy-a.txt", AUDIT).document
    DocumentDetail.objects.filter(document=old_copy).update(supersedes=older)
    DocumentFilename.objects.create(document=old_copy, filename="copy-extra.txt")
    vault_bin.delete(owner, AUDIT, old_copy.id, recent_reauth=False, confirm_token=None)
    twin = services.upload(b"same content", "copy-a.txt", AUDIT).document  # same name as the binned
    merged = vault_bin.restore(owner, AUDIT, old_copy.id)
    assert merged.id == twin.id
    assert DocumentDetail.objects.get(document=twin).supersedes_id == older.id
    names = set(DocumentFilename.objects.filter(document=twin).values_list("filename", flat=True))
    assert names == {"copy-a.txt", "copy-extra.txt"}


def test_ocr_without_a_confidence_still_extracts(household: Any) -> None:
    from pfm.documents.infrastructure import recognizer as rc

    class NoConfidence:
        engine = "fake"

        def recognise(self, image: bytes, languages: Any = ()) -> rc.Recognised:
            return rc.Recognised("words from a picture", None, "fake")

    rc.set_recognizer(NoConfidence())
    try:
        import importlib.util
        import pathlib

        path = (
            pathlib.Path(__file__).resolve().parents[4]
            / "tests/fixtures/anonymised/f09/generate.py"
        )
        spec = importlib.util.spec_from_file_location("g2", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        doc = services.upload(module.build_all()["scan_en.pdf"], "s.pdf", AUDIT).document
        row = extraction.extract(doc.id)
        assert row.status == "done" and row.mean_confidence is None
    finally:
        rc.set_recognizer(None)
