"""T015: the per-tenant search key is derived, never stored, and differs across tenants."""

from __future__ import annotations

import uuid

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from pfm.documents.application import keys

A, B = uuid.uuid4(), uuid.uuid4()
SECRET = "dGVzdC1vbmx5LXNlYXJjaC1rZXktMzItYnl0ZXMhISE"


@override_settings(DOCUMENT_SEARCH_KEY=SECRET)
def test_key_is_deterministic_and_tenant_specific() -> None:
    assert keys.search_key(A) == keys.search_key(A)
    assert keys.search_key(A) != keys.search_key(B)
    assert len(keys.search_key(A)) == 32


@override_settings(DOCUMENT_SEARCH_KEY=SECRET)
def test_blind_tokens_differ_across_tenants_and_hide_the_word() -> None:
    assert keys.blind_token(A, "chai") == keys.blind_token(A, "chai")
    assert keys.blind_token(A, "chai") != keys.blind_token(B, "chai")
    assert keys.blind_token(A, "chai") != keys.blind_token(A, "tea")
    assert "chai" not in keys.blind_token(A, "chai")


@override_settings(DOCUMENT_SEARCH_KEY="", DEBUG=False)
def test_the_key_is_required_outside_development() -> None:
    with pytest.raises(ImproperlyConfigured):
        keys.search_key(A)


@override_settings(DOCUMENT_SEARCH_KEY="", DEBUG=True)
def test_development_derives_a_key_when_none_is_set() -> None:
    assert len(keys.search_key(A)) == 32


@override_settings(DOCUMENT_SEARCH_KEY="AAAA")
def test_a_key_of_the_wrong_length_is_refused() -> None:
    with pytest.raises(ImproperlyConfigured):
        keys.search_key(A)


def test_the_current_tenant_is_used_by_default(household: object) -> None:
    from pfm.common.tenancy import current_tenant_id

    with override_settings(DOCUMENT_SEARCH_KEY=SECRET):
        assert keys.search_key() == keys.search_key(current_tenant_id())
