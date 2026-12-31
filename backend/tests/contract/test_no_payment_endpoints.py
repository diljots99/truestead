"""T152: no path or operation in the schema can initiate a payment or move money (FR-029)."""

from __future__ import annotations

import re

from drf_spectacular.generators import SchemaGenerator

# Verbs and nouns that mean "make a payment". The product only records and matches payments.
FORBIDDEN = re.compile(
    r"(^|[/_-])(pay|payments?|checkout|charge|disburse|remit|transfer-funds)($|[/_-])"
)
# These only record a payment already made elsewhere: no money moves.
ALLOWED = {
    "/payment-credits",
    "/payment-credits/{}/assign",
    "/cards/{}/outside-payments",
    "/covers/{}/payments",  # links a payment already made to a cover: no money moves
    "/tax/people/{}/payments",  # links a ledger entry already posted as tax paid
    "/insurance/premium-dues/{}/payments",  # matches a premium to a payment already made
    "/insurance/premium-payments/{}/void",  # undoes such a match
    "/bill-payments",  # records in the ledger a payment made elsewhere, against its bills
    "/bill-payments/{}/reverse",  # undoes that record
    "/calculators/part-payment",  # a calculator
}


def test_no_operation_initiates_a_payment() -> None:
    live = SchemaGenerator().get_schema(request=None, public=True)
    offenders = []
    for path, item in live["paths"].items():
        clean = re.sub(r"\{[^}]+\}", "{}", path.removeprefix("/api/v1"))
        if clean in ALLOWED:
            continue
        for method, op in item.items():
            if method not in {"post", "put", "patch"}:
                continue
            if FORBIDDEN.search(clean) or FORBIDDEN.search(op.get("operationId", "")):
                offenders.append((clean, method))
    assert offenders == []
