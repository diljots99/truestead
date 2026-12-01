"""T013: accounts tables: RLS, read-only reference data, check constraints, keyring."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.accounts.infrastructure import crypto
from pfm.accounts.infrastructure.models import (
    AccountKeyring,
    CreditCardDetails,
    CustomInstitution,
    FinancialAccount,
    Institution,
)
from pfm.common.tenancy import tenant_context
from pfm.ledger.application import accounts_port as port

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 11, 30)


def make(nickname: str = "Main", type: str = "savings", **extra: Any) -> FinancialAccount:
    ref = uuid.uuid4()
    backing = port.create_backing_account(
        name=nickname,
        type="liability" if type == "credit_card" else "asset",
        currency="INR",
        external_ref=ref,
    )
    fields: dict[str, Any] = {"institution_id": "HDFC"}
    fields.update(extra)
    return FinancialAccount.objects.create(
        id=ref,
        type=type,
        nickname=nickname,
        currency="INR",
        ledger_account_id=backing.id,
        open_date=TODAY,
        created_by="t",
        **fields,
    )


def test_the_institution_list_is_seeded_and_covers_the_main_kinds() -> None:
    kinds = set(Institution.objects.values_list("kind", flat=True))
    assert kinds == {
        "bank",
        "small_finance_bank",
        "payments_bank",
        "card_issuer",
        "nbfc",
        "post_office",
        "wallet_provider",
    }
    assert Institution.objects.count() >= 70
    assert Institution.objects.get(code="HDFC").ifsc_prefix == "HDFC"
    assert set(Institution.objects.values_list("dataset_version", flat=True)) == {"institutions_v1"}


def test_the_application_role_can_read_but_not_change_institutions(household: Any) -> None:
    assert Institution.objects.filter(code="SBI").exists()
    for sql in (
        "INSERT INTO institution (code, name, short_name, kind, active, dataset_version) "
        "VALUES ('X', 'X', 'X', 'bank', true, 'v')",
        "UPDATE institution SET name = 'x' WHERE code = 'SBI'",
        "DELETE FROM institution WHERE code = 'SBI'",
    ):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(sql)


def test_a_household_cannot_see_another_households_accounts(
    household: Any, other_household: Any
) -> None:
    mine = make("Mine")
    CustomInstitution.objects.create(name="Local Co-op", created_by="t")
    with connection.cursor() as cursor:
        for table in (
            "financial_account",
            "credit_card_details",
            "custom_institution",
            "account_keyring",
        ):
            cursor.execute(
                f"SELECT count(*) FROM {table} WHERE tenant_id = %s",
                [str(other_household["tenant"].id)],
            )
            assert cursor.fetchone()[0] == 0, table
    with tenant_context(other_household["tenant"].id):
        assert FinancialAccount.objects.count() == 0 and CustomInstitution.objects.count() == 0
        assert not FinancialAccount.objects.filter(id=mine.id).exists()


def test_an_account_has_exactly_one_institution_except_a_cash_wallet(household: Any) -> None:
    custom = CustomInstitution.objects.create(name="Local Co-op", created_by="t")
    make("Coop", custom_institution_id=custom.id, institution_id=None)
    make("Wallet", type="cash_wallet", institution_id=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        make("Both", custom_institution_id=custom.id)  # both set
    with pytest.raises(IntegrityError), transaction.atomic():
        make("Neither", institution_id=None)  # a savings account needs one


def test_number_fields_travel_together_with_last4(household: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make("Half", number_ciphertext=b"x")  # ciphertext without index and key version
    with pytest.raises(IntegrityError), transaction.atomic():
        make("NoLast4", number_ciphertext=b"x", number_index="a" * 64, key_version=1)
    make("Last4Only", last4="1234")
    make("All", number_ciphertext=b"x", number_index="a" * 64, key_version=1, last4="1234")


def test_nicknames_are_unique_among_open_accounts_only(household: Any) -> None:
    first = make("Salary")
    with pytest.raises(IntegrityError), transaction.atomic():
        make("salary")  # same name, ignoring case
    FinancialAccount.objects.filter(id=first.id).update(state="closed")
    make("Salary")  # a closed account's name is free again


def test_credit_limit_cannot_be_negative(household: Any) -> None:
    card = make("Card", type="credit_card")
    CreditCardDetails.objects.create(account=card, credit_limit="150000.00", network="visa")
    other = make("Card 2", type="credit_card")
    with pytest.raises(IntegrityError), transaction.atomic():
        CreditCardDetails.objects.create(account=other, credit_limit="-1")


def test_the_database_stores_no_plaintext_account_number(household: Any) -> None:
    account = make("Secret")
    keys = crypto.load_keyring()
    stored = crypto.protect_number(keys, household["tenant"].id, account.id, "123456789012")
    FinancialAccount.objects.filter(id=account.id).update(
        number_ciphertext=stored.ciphertext,
        number_index=stored.index,
        key_version=stored.key_version,
        last4=stored.last4,
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT row_to_json(f)::text FROM financial_account f WHERE id = %s", [account.id]
        )
        dump = cursor.fetchone()[0]
    assert "123456789012" not in dump
    row = FinancialAccount.objects.get(id=account.id)
    assert (
        crypto.reveal_number(keys, household["tenant"].id, account.id, bytes(row.number_ciphertext))
        == "123456789012"
    )


def test_the_keyring_is_created_once_stays_wrapped_and_is_never_changed(
    household: Any, other_household: Any
) -> None:
    first = crypto.load_keyring()
    again = crypto.load_keyring()
    assert first == again and first.version == 1
    row = AccountKeyring.objects.get()
    assert first.data_key not in bytes(row.wrapped_data_key) and first.index_key not in bytes(
        row.wrapped_index_key
    )
    with pytest.raises(LookupError):
        crypto.load_keyring(version=9)
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("UPDATE account_keyring SET version = 2")
    with tenant_context(other_household["tenant"].id):
        assert crypto.load_keyring().data_key != first.data_key  # separate keys per household
    assert crypto.current_tenant() == household["tenant"].id
