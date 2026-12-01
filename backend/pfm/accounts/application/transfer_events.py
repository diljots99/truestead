"""React to postings: remember payment references and queue matching (T071)."""

from __future__ import annotations

from pfm.accounts.application import transfers
from pfm.accounts.domain import references as refs
from pfm.accounts.infrastructure import repositories
from pfm.ledger.application import accounts_port
from pfm.ledger.application.events import EntriesPosted


def on_entries_posted(event: EntriesPosted) -> None:
    """Runs inside the posting transaction. It only records references; matching itself waits for
    the commit, so it never slows or fails a posting."""
    if not repositories.accounts_by_ledger_ids({account for account, _ in event.lines}):
        return
    description = accounts_port.entry_descriptions([event.entry_id]).get(event.entry_id, "")
    for ref in refs.extract(description):
        accounts_port.add_reference(event.entry_id, ref.kind, ref.value, "extracted", "system")
    transfers.queue_matching()
