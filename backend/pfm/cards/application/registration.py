"""React to F02 registering a credit card: create the profile and the first limit version."""

from __future__ import annotations

from pfm.accounts.application.events import AccountRegistered, CardLimitEdited
from pfm.audit.application.services import SYSTEM
from pfm.cards.application import limits
from pfm.cards.infrastructure.models import CardLimitVersion, CardProfile
from pfm.common.clock import household_today
from pfm.identity.application.membership import current_tenant


def on_account_registered(event: AccountRegistered) -> None:
    if event.type != "credit_card":
        return
    profile, created = CardProfile.objects.get_or_create(account_id=event.account_id)
    if created and not profile.limits.exists():
        limits.add_version(
            SYSTEM, profile, event.open_date, event.limit, CardLimitVersion.Source.REGISTRATION
        )


def on_limit_edited(event: CardLimitEdited) -> None:
    """The account screen changed the limit: keep the history in step (OQ-1)."""
    profile = CardProfile.objects.filter(account_id=event.account_id).first()
    if profile is None:
        return
    day = household_today(current_tenant().time_zone)
    latest = profile.limits.order_by("-effective_from").first()
    if latest is not None and latest.effective_from >= day:
        return  # a version for today or later already says what the owner chose
    limits.add_version(SYSTEM, profile, day, event.limit, CardLimitVersion.Source.OWNER)
