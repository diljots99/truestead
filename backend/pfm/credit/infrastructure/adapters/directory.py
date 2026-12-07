"""The default member directory: display names from the identity module.

The platform keeps no PAN for a person yet, so the identity check reads "could not verify" until a
PAN source registers (research R15).
"""

from __future__ import annotations

import uuid

from pfm.identity.application.membership import Person


class IdentityDirectory:
    def display_name(self, member_id: uuid.UUID) -> str:
        person = Person.objects.filter(id=member_id).first()
        return person.display_name if person else "this member"

    def pan_index(self, member_id: uuid.UUID) -> bytes | None:
        return None
