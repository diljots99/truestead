"""`audit.batch()` writes the same hash chain as one-by-one records, in one insert."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.audit.application import services
from pfm.audit.application.services import AuditActor, batch, record_audit, verify_chain
from pfm.audit.infrastructure.models import AuditRecord

pytestmark = pytest.mark.django_db
ACTOR = AuditActor("user", "u1", "api", "")


def test_a_batch_continues_the_chain_and_inserts_once(
    household: Any, django_assert_max_num_queries: Any
) -> None:
    record_audit(ACTOR, "before", "thing", 1)
    with django_assert_max_num_queries(6):  # lock, tip, one insert, a savepoint
        with batch():
            made = [record_audit(ACTOR, "bulk", "thing", n, after={"n": n}) for n in range(5)]
            with batch():  # a nested block joins the outer one
                made.append(record_audit(ACTOR, "bulk", "thing", 5))
    assert [r.sequence for r in made] == [2, 3, 4, 5, 6, 7]
    assert verify_chain() == (True, 7, None)
    record_audit(ACTOR, "after", "thing", 9)
    assert verify_chain() == (True, 8, None)
    assert AuditRecord.objects.filter(action="bulk").count() == 6


def test_an_empty_batch_writes_nothing_and_a_failed_one_is_dropped(household: Any) -> None:
    with batch():
        pass
    assert AuditRecord.objects.count() == 0
    with pytest.raises(RuntimeError), batch():
        record_audit(ACTOR, "lost", "thing", 1)
        raise RuntimeError
    assert AuditRecord.objects.count() == 0
    record_audit(ACTOR, "first", "thing", 1)
    assert verify_chain() == (True, 1, None)
    assert services._batch.get() is None
