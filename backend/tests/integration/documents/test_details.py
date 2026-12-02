"""Details service, audit helper, read model, list filters and the ledger link targets."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import audit as vault_audit
from pfm.documents.application import details, readmodel, search, services
from pfm.documents.infrastructure.models import Document, DocumentDetail
from pfm.identity.application.membership import Actor
from pfm.ledger.application import entries, link_targets

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


def doc(n: int = 1, actor: AuditActor = AUDIT) -> Document:
    return services.upload(b"%PDF-1.7\n" + str(n).encode(), f"{n}.pdf", actor).document


def owner(household: Any) -> Actor:
    from pfm.identity.application.membership import actor_for

    return actor_for(household["owner"].pk)


def test_update_audits_before_and_after_and_bumps_the_version(household: Any) -> None:
    d = doc()
    changed = details.update_details(
        owner(household),
        AUDIT,
        d.id,
        {
            "doc_type": "receipt",
            "document_date": "2026-04-02",
            "issuer_name": "Chai & Co.",
            "tags": [" Tea ", "tea", "", "Cash"],
            "notes": "paid",
            "expires_on": "2027-01-01",
            "renew_by": dt.date(2026, 12, 1),
        },
        expected_version=1,
    )
    assert changed.details_version == 2 and changed.tags == ["tea", "cash"]
    assert changed.issuer_key == "chai co"
    record = AuditRecord.objects.filter(action="details_update").latest("sequence")
    assert record.before["doc_type"] is None and record.after["doc_type"] == "receipt"
    assert record.after["notes_changed"] is True and "paid" not in str(record.after)
    unchanged = details.update_details(owner(household), AUDIT, d.id, {"doc_type": "receipt"})
    assert unchanged.details_version == 2
    assert details.needs_details(unchanged) is False
    assert len(details.types()) == 20


@pytest.mark.parametrize(
    "changes",
    [
        {"nope": 1},
        {"doc_type": "nope"},
        {"document_date": "not-a-date"},
        {"tags": ["x" * 41]},
        {"tags": [f"t{i}" for i in range(21)]},
        {"notes": "n" * 2001},
        {"expires_on": "2026-01-01", "renew_by": "2026-02-01"},
    ],
)
def test_invalid_details_are_refused(household: Any, changes: dict[str, Any]) -> None:
    d = doc()
    with pytest.raises(details.InvalidDetails):
        details.update_details(owner(household), AUDIT, d.id, changes)


def test_sensitivity_defaults_from_the_type_and_override_is_owner_only(household: Any) -> None:
    d = doc()
    medical = details.update_details(owner(household), AUDIT, d.id, {"doc_type": "medical_record"})
    assert medical.is_sensitive is True
    receipt = details.update_details(owner(household), AUDIT, d.id, {"doc_type": "receipt"})
    assert receipt.is_sensitive is False
    forced = details.update_details(owner(household), AUDIT, d.id, {"is_sensitive": True})
    assert forced.is_sensitive is True
    member = Actor(2, "member", uuid.uuid4())
    mine = doc(2, AuditActor("user", "2", "api", ""))
    with pytest.raises(details.OwnerOnly):
        details.update_details(member, AUDIT, mine.id, {"is_sensitive": True})
    # a member may accept the type's own default
    ok = details.update_details(member, AUDIT, mine.id, {"doc_type": "identity_document"})
    assert ok.is_sensitive is True
    same = details.update_details(member, AUDIT, mine.id, {"is_sensitive": True})
    assert same.is_sensitive is True


def test_a_stale_version_conflicts(household: Any) -> None:
    d = doc()
    with pytest.raises(details.DetailsChanged):
        details.update_details(owner(household), AUDIT, d.id, {"notes": "x"}, expected_version=9)


def test_issuer_key_and_set_initial(household: Any) -> None:
    assert details.issuer_key(None) is None and details.issuer_key("!!!") is None
    d = doc()
    detail = details.set_initial(d, {"doc_type": "invoice", "issuer_name": "  "}, AUDIT)
    assert detail.doc_type == "invoice" and detail.issuer_name is None
    assert details.get_detail(d.id).details_version == 2
    from pfm.common.problems import NotVisible

    with pytest.raises(NotVisible):
        details.get_detail(uuid.uuid4())


def test_audit_helper_vocabulary_masks_names_and_drops_unsafe_keys(household: Any) -> None:
    d = doc()
    with pytest.raises(vault_audit.UnknownAuditAction):
        vault_audit.audit_document(AUDIT, "teleport", d)
    vault_audit.audit_document(
        AUDIT, "open", d, before={"password": "x", "sha256": "ab"}, filename="HDFC-statement.pdf"
    )
    vault_audit.audit_document(AUDIT, "open", d, filename="noextension")
    vault_audit.audit_document(AUDIT, "open", d, filename="")
    rows = list(AuditRecord.objects.filter(action="open").order_by("sequence"))
    assert rows[0].before == {"sha256": "ab"} and rows[0].after == {"filename": "H***.pdf"}
    assert rows[1].after == {"filename": "n***"} and rows[2].after == {"filename": ""}


def test_read_model_for_binned_and_extracted_documents(household: Any) -> None:
    d = doc()
    Document.objects.filter(id=d.id).update(
        lifecycle="in_bin", binned_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    )
    d.refresh_from_db()
    shown = readmodel.summary(d, None)
    assert shown["purge_after"] == dt.datetime(2026, 1, 31, tzinfo=dt.UTC)
    assert shown["doc_type"] is None and shown["tags"] == [] and shown["is_sensitive"] is False
    assert readmodel.extraction_status(d) == "pending"
    d.is_locked = True
    assert readmodel.extraction_status(d) == "locked"


def test_list_filters_cover_links_people_and_expiry(household: Any) -> None:
    a, b = doc(1), doc(2)
    DocumentDetail.objects.filter(document=a).update(expires_on=dt.date(2026, 5, 1))
    DocumentDetail.objects.filter(document=b).update(renew_by=dt.date(2026, 4, 1))
    me = owner(household)

    def ids(**kw: Any) -> set[str]:
        return {r["id"] for r in search.list_documents(me, search.Filters(**kw)).results}

    assert ids(expiring_before=dt.date(2026, 4, 15)) == {str(b.id)}
    assert ids(expiring_before=dt.date(2026, 6, 1)) == {str(a.id), str(b.id)}
    person = uuid.uuid4()
    from pfm.documents.infrastructure.models import DocumentLink

    DocumentLink.objects.create(document=a, target_type="person", target_id=person, created_by="1")
    assert ids(person_id=person) == {str(a.id)}
    assert ids(linked_to_id=person) == {str(a.id)} and ids(linked_to_type="person") == {str(a.id)}
    DocumentDetail.objects.filter(document=b).update(supersedes=a)
    assert ids() == {str(b.id)} and ids(include_superseded=True) == {str(a.id), str(b.id)}


def test_ledger_link_targets(household: Any, member: Any, accounts: dict[str, Any]) -> None:
    from pfm.identity.application.membership import actor_for

    client, membership = member
    owner_actor = actor_for(household["owner"].pk)
    member_actor = actor_for(client.handler._force_user.pk)
    account = link_targets.LedgerAccountTarget()
    ids = [accounts["hdfc"].id, accounts["icici"].id]
    assert account.exists(ids[0]) and not account.exists(uuid.uuid4())
    assert set(account.labels(ids).values()) == {"HDFC Savings", "ICICI Card"}
    assert account.visible_to(owner_actor, ids) == set(ids)
    assert account.visible_to(member_actor, ids) == {accounts["icici"].id}
    person = link_targets.PersonTarget()
    me = household["owner"]
    from pfm.identity.application import people

    owner_person = next(p for p in people.list_people() if p.display_name == "Owner")
    assert person.exists(owner_person.id) and not person.exists(uuid.uuid4())
    assert person.labels([owner_person.id]) == {owner_person.id: "Owner"}
    assert person.visible_to(owner_actor, [owner_person.id, uuid.uuid4()]) == {owner_person.id}
    assert person.visible_to(member_actor, [owner_person.id, membership.person_id]) == {
        membership.person_id
    }
    assert me is not None
    entry = link_targets.JournalEntryTarget()
    assert entry.labels([uuid.uuid4()]) == {}
    assert entries.visible_document  # the F01 name still exists as a thin call
    link_targets.register_all()  # idempotent
