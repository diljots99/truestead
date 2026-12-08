from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.accounts.infrastructure"
    label = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: connect this module to the others (they never import it)."""
        from pfm.accounts.application import break_detection, holdings, transfer_events
        from pfm.accounts.application.link_targets import register_all
        from pfm.common import events
        from pfm.identity.application import people
        from pfm.ledger.application.events import EntriesPosted

        register_all()  # documents can be linked to accounts and statements

        # a person who holds or bears an account can't be made inactive
        people.register_deactivation_guard(holdings.holding_guard)

        # a posting that changes a reconciled statement's balance flags it, in the same transaction
        events.register(
            EntriesPosted,
            break_detection.on_entries_posted,
            batch=break_detection.on_entries_posted_batch,
        )
        # references are read from narrations as entries are posted, and matching is queued
        events.register(
            EntriesPosted,
            transfer_events.on_entries_posted,
            batch=transfer_events.on_entries_posted_batch,
        )

        # the dashboard reads accounts through the net-worth contributor port (F07)
        from pfm.accounts.application.networth_adapter import (
            AccountsContributor,
            AccountsShareResolver,
        )
        from pfm.common import registry

        registry.register_contributor(AccountsContributor())
        registry.register_source("share_resolver", AccountsShareResolver())
