"""The default port set: real adapters where the other module has a public interface."""

from __future__ import annotations

from pfm.insurance.application.ports import Ports
from pfm.insurance.infrastructure.adapters import stubs
from pfm.insurance.infrastructure.adapters.ledger import LedgerAdapter
from pfm.insurance.infrastructure.adapters.misc import DocumentsAdapter, PeopleAdapter


def default_ports() -> Ports:
    return Ports(
        ledger=LedgerAdapter(),
        obligations=stubs.StubObligationsAdapter(),
        documents=DocumentsAdapter(),
        assets=stubs.StubAssetsAdapter(),
        reader=stubs.StubReaderAdapter(),
        loans=stubs.StubLoansAdapter(),
        income=stubs.StubIncomeAdapter(),
        people=PeopleAdapter(),
    )
