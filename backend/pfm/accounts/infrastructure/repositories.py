"""Tenant-scoped reads and writes for institutions and financial accounts (T025)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from decimal import Decimal

from django.db.models import Max, Q, QuerySet

from pfm.accounts.infrastructure.models import (
    CreditCardDetails,
    CustomInstitution,
    FinancialAccount,
    HoldingShare,
    HoldingVersion,
    Institution,
    Statement,
)


def search_institutions(query: str | None, kind: str | None) -> list[Institution]:
    """Shared institutions, filtered by a name search and a kind."""
    qs = Institution.objects.filter(active=True)
    if kind and kind != "custom":
        qs = qs.filter(kind=kind)
    elif kind == "custom":
        return []
    if query:
        qs = qs.filter(
            Q(name__icontains=query) | Q(short_name__icontains=query) | Q(code__iexact=query)
        )
    return list(qs.order_by("name"))


def search_custom_institutions(query: str | None, kind: str | None) -> list[CustomInstitution]:
    if kind and kind != "custom":
        return []
    qs = CustomInstitution.objects.all()
    if query:
        qs = qs.filter(name__icontains=query)
    return list(qs.order_by("name"))


def custom_institution_named(name: str) -> CustomInstitution | None:
    row: CustomInstitution | None = CustomInstitution.objects.filter(
        name__iexact=name.strip()
    ).first()
    return row


def create_custom_institution(name: str, created_by: str) -> CustomInstitution:
    row: CustomInstitution = CustomInstitution.objects.create(
        name=name.strip(), created_by=created_by
    )
    return row


def custom_institution_exists(custom_id: uuid.UUID) -> bool:
    return CustomInstitution.objects.filter(id=custom_id).exists()


def institution_by_code(code: str) -> Institution | None:
    row: Institution | None = Institution.objects.filter(code=code, active=True).first()
    return row


def accounts() -> QuerySet[FinancialAccount]:
    return FinancialAccount.objects.select_related("institution", "custom_institution", "card")


def account_by_id(account_id: uuid.UUID) -> FinancialAccount | None:
    row: FinancialAccount | None = accounts().filter(id=account_id).first()
    return row


def accounts_by_ledger_ids(ledger_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, FinancialAccount]:
    return {
        a.ledger_account_id: a for a in accounts().filter(ledger_account_id__in=list(ledger_ids))
    }


def card_details(account_id: uuid.UUID) -> CreditCardDetails | None:
    row: CreditCardDetails | None = CreditCardDetails.objects.filter(account_id=account_id).first()
    return row


# ------------------------------------------------------------------ holdings
def versions(account_id: uuid.UUID) -> list[HoldingVersion]:
    """Holding versions of an account with their shares, newest first."""
    return list(
        HoldingVersion.objects.filter(account_id=account_id)
        .prefetch_related("shares")
        .order_by("-effective_from")
    )


def checked_to(account_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dt.date]:
    """The last day each account has been reconciled to (accounts never reconciled are absent)."""
    rows = (
        Statement.objects.filter(account_id__in=list(account_ids), state="reconciled")
        .values("account_id")
        .annotate(last=Max("period_end"))
    )
    return {row["account_id"]: row["last"] for row in rows}


def versions_for_accounts(
    account_ids: Iterable[uuid.UUID],
) -> dict[uuid.UUID, list[HoldingVersion]]:
    found: dict[uuid.UUID, list[HoldingVersion]] = {}
    for version in (
        HoldingVersion.objects.filter(account_id__in=list(account_ids))
        .prefetch_related("shares")
        .order_by("-effective_from")
    ):
        found.setdefault(version.account_id, []).append(version)
    return found


def version_exists(account_id: uuid.UUID, effective_from: dt.date) -> bool:
    return HoldingVersion.objects.filter(
        account_id=account_id, effective_from=effective_from
    ).exists()


def insert_version(
    account_id: uuid.UUID,
    effective_from: dt.date,
    reason: str | None,
    created_by: str,
    shares: Iterable[tuple[uuid.UUID, Decimal, Decimal]],
) -> HoldingVersion:
    version: HoldingVersion = HoldingVersion.objects.create(
        account_id=account_id, effective_from=effective_from, reason=reason, created_by=created_by
    )
    HoldingShare.objects.bulk_create(
        [
            HoldingShare(
                tenant_id=version.tenant_id,
                version=version,
                person_id=person,
                legal_pct=legal,
                responsibility_pct=responsibility,
            )
            for person, legal, responsibility in shares
        ]
    )
    return version


def persons_with_current_share(person_id: uuid.UUID, today: dt.date) -> list[FinancialAccount]:
    """Open accounts on which this person holds a share in the version valid today."""
    out: list[FinancialAccount] = []
    for account in FinancialAccount.objects.exclude(state__in=["closed", "replaced"]):
        valid = (
            HoldingVersion.objects.filter(account=account, effective_from__lte=today)
            .order_by("-effective_from")
            .first()
        )
        if valid and HoldingShare.objects.filter(version=valid, person_id=person_id).exists():
            out.append(account)
    return out


# ------------------------------------------------------------------ duplicates and lookups
def possible_duplicates(
    *,
    type: str,
    institution_code: str | None,
    custom_institution_id: uuid.UUID | None,
    number_index: str | None,
    last4: str | None,
    exclude_id: uuid.UUID | None = None,
) -> list[FinancialAccount]:
    """Open accounts with the same institution and type and the same number, or the same last 4."""
    if institution_code is None and custom_institution_id is None:
        return []
    qs = FinancialAccount.objects.exclude(state__in=["closed", "replaced"]).filter(type=type)
    qs = (
        qs.filter(institution_id=institution_code)
        if institution_code
        else qs.filter(custom_institution_id=custom_institution_id)
    )
    match = Q()
    if number_index:
        match |= Q(number_index=number_index)
    if last4:
        match |= Q(last4=last4)
    if not match:
        return []
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return list(qs.filter(match).order_by("created_at"))


def nickname_taken(nickname: str, exclude_id: uuid.UUID | None = None) -> bool:
    qs = FinancialAccount.objects.exclude(state__in=["closed", "replaced"]).filter(
        nickname__iexact=nickname.strip()
    )
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()
