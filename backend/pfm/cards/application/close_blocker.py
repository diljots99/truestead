"""F02 may not close a card while EMI plans are open (R13)."""

from __future__ import annotations

import uuid

from pfm.cards.application import emi
from pfm.cards.infrastructure.models import CardProfile


def blocking_reasons(account_id: uuid.UUID) -> list[str]:
    profile = CardProfile.objects.filter(account_id=account_id).first()
    if profile is None:
        return []
    return [
        f"an EMI plan of {plan.principal} started {plan.start_date.isoformat()} is still "
        f"{plan.state.replace('_', ' ')}"
        for plan in emi.active_plans(profile)
    ]
