"""Documents and people adapters over the public application layers of those modules."""

from __future__ import annotations

import datetime as dt
import uuid

from pfm.insurance.application.ports import PersonRef


class DocumentsAdapter:
    def link(self, document_id: uuid.UUID, policy_id: uuid.UUID) -> None:
        from pfm.audit.application.services import SYSTEM
        from pfm.documents.application import links

        links.link(SYSTEM, document_id, "insurance_policy", policy_id, is_evidence=True)


class PeopleAdapter:
    def get_person(self, person_id: uuid.UUID) -> PersonRef | None:
        from pfm.identity.application import people

        try:
            p = people.get_person(person_id)
        except Exception:
            return None
        return PersonRef(p.id, p.display_name, p.relationship, p.in_household)

    def list_people(self) -> list[PersonRef]:
        from pfm.identity.application import people

        return [
            PersonRef(p.id, p.display_name, p.relationship, p.in_household)
            for p in people.list_people(include_inactive=False)
        ]

    def birth_date(self, person_id: uuid.UUID) -> dt.date | None:
        from pfm.tax.application import profile

        found = profile.latest(person_id)
        return found.date_of_birth if found else None
