"""AccountNumberService.reveal(): show a full number to its owner or a legal holder (T038, R4).

Every reveal is audited and rate-limited, and the number is never logged.
"""

from __future__ import annotations

import datetime as dt

from django.conf import settings

from pfm.accounts.application import holdings
from pfm.accounts.application.errors import NotAHolder, RateLimited
from pfm.accounts.infrastructure import crypto
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.audit.application.services import AuditActor, count_recent, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor, current_tenant

ACTION = "account_number.revealed"


def reveal(actor: Actor, audit: AuditActor, account: FinancialAccount) -> tuple[str, dt.datetime]:
    if not actor.is_owner:
        shares = holdings.shares_for(account.id, holdings.today())
        if not any(s.person_id == actor.person_id and s.legal_pct > 0 for s in shares):
            raise NotAHolder(
                "Only the owner or a legal holder of this account can see the full number."
            )
    if account.number_ciphertext is None:
        problem = Problem("No full number was saved for this account, only the last four digits.")
        problem.code = "no_full_number"
        raise problem
    now = get_clock().now()
    limit = settings.REVEAL_RATE_LIMIT_PER_HOUR
    if count_recent(audit.actor_id, ACTION, now - dt.timedelta(hours=1)) >= limit:
        raise RateLimited(f"You can reveal {limit} account numbers an hour. Try again later.")
    number = crypto.reveal_number(
        crypto.load_keyring(account.key_version),
        current_tenant().id,
        account.id,
        bytes(account.number_ciphertext),
    )
    record_audit(audit, ACTION, "financial_account", account.id, after={"last4": account.last4})
    return number, now
