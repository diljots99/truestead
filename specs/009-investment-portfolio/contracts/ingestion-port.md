# Module contracts: what F06 needs and offers

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md) | **Research**: [../research.md](../research.md)

`pfm.investments` talks to other modules only through their `application` layers (Principle VII).
This file states the interfaces it **needs from other modules** (so their plans can match them) and
the ones it **offers** (so F05, F07, F14 and others read F06 without touching its tables). Types are
described in words, not code. Where the other feature has no plan yet, F06 defines a port and tests
with a fake.

## 1. Needed from F03 Ingestion (`ingestion.application`) — decided: F03 provides it (owner decision 2 Dec 2026, O-01)

| Need | Behaviour |
|---|---|
| `register_statement_kind(kind, reader_set, gate, posting_adapter)` | F06 registers `cas_mf`, `cas_demat`, `epf_passbook`, `nps_statement`, `broker_tradebook`, `broker_holdings`. The pipeline (vault, reader selection, review queue, de-duplication hook, audit) is F03's. |
| Pluggable **gate** | A gate is a pure function from a reader's extracted structure to pass or fail with per-item checks. F03's money-balance gate is one implementation; F06's are unit-balance gates. A failing gate sends the statement to review and posts nothing (FR-006). |
| **Posting adapter** | F03 calls the adapter inside one transaction after the gate passes and the owner confirms. The adapter returns the created records or raises, and F03 rolls back. |
| Reader versioning and household readers | As F03 FR-009a–g: declarative, deterministic, versioned; reader and version recorded on every transaction. |
| Provenance | Every extracted line carries document id, page and row, which F06 stores. |
| PDF text layer, passwords | From F03 and F09; F06 adds no PDF dependency. |
| Review queue entries of kind `investment` | So discrepancies and failed gates show in the same queue. |

If F03's plan cannot offer this shape, F06 falls back to a thin in-module pipeline that reuses only
the vault and the review queue; the change is confined to `investments.infrastructure.imports`.

## 2. Needed from F01 / F02 (`ledger.application`, `accounts.application`)

| Need | Source |
|---|---|
| `create_backing_account`, `set_parties`, `balances`, `lines_in_range` | F02 `accounts_port` (already planned) |
| Posting templates named in [../data-model.md](../data-model.md) | F06 adds them to `ledger.domain.templates`; the ledger remains the only place entries are built |
| Reclassification of an existing entry line to another account, linked to the original | F01 US2 |
| Locked-period check and reversal dated in an open period | F01 US9 |
| `accounts.application.deposit_valuations(as_of)` | New F02 read function returning FD and RD value, source, date and status per deposit (FR-028) |
| `accounts.application.match_candidates(...)` | New F02 function exposing the transfer-matching rules for an external leg: given amount, currency, date window and optional reference, return ranked bank lines with reasons |
| `ExchangeRate` lookup: latest rate on or before a date | F02 (INR per unit, with date and source) |
| `pfm.common.shares` | Shared share-set validation extracted from F02 (R10) |

## 3. Needed from F09 Document vault (`documents.application`)

Store originals, hash, saved statement passwords (opt-in), invoice links for metal items, and return
document ids for provenance.

## 4. Ports F06 defines for features that have no plan yet

| Port | Direction | Purpose | Until the other feature exists |
|---|---|---|---|
| `ObligationsPort.sync_sip(plan)` / `status(plan)` | out to F10 | An obligation per SIP instalment; paid or missed status comes back | No-op adapter; F06 computes instalments made and missed from the plan and CAS data and says so on screen (O-09) |
| `LoansPort.loan_summary(loan_id)` | out to F05 | Validate a pledge request and show the loan name | Fake returning an id-only summary |

## 5. Offered by F06 (`investments.application`, read DTOs; nothing else is importable)

| Function | Consumer | Returns |
|---|---|---|
| `holding_valuations(as_of, view)` | F07 net worth | Per holding: asset class, cost, market value, status, source, date, stale, owner's share, flags for held-in-others'-name; plus `unvalued` list. Never mixes cost and value. |
| `retirement_totals(as_of)` | F07, F08 | Balances with as-of dates and statuses |
| `pledge_status(loan_id)` and `pledged_items_value(loan_id, as_of)` | F05 | Items pledged to a loan, their metal-content value with source and date, status; supports the loan-to-value ratio. |
| `pledge_items(loan_id, item_ids, from_date)` / `release_pledge(...)` | F05 | Creates or closes the pledge (audited) |
| `realised_gains(fy)` | F14 | Per sale and lot: acquisition date, sale date, units, cost, proceeds, gain, holding period, asset class, foreign flag; INR figures for foreign holdings |
| `income_summary(fy)` | F14, F17 | Dividends, interest, distributions, TDS by holding |
| `foreign_asset_statement(calendar_year)` | F14 | See the OpenAPI schema |
| `section_80c_contributions(fy)` | F14 | PPF, EPF employee contributions, tax-saving fund purchases flagged by instrument |
| `allocation(as_of, view)` and `returns(scope, period)` | F12, F17, F18 | As the API schemas |
| `sip_status(as_of)` | F10, F11 | Plans with next due dates |
| Domain event `HoldingValuationInputsChanged` | F07 cache invalidation | Emitted when a transaction, price batch or stated value changes valuation inputs |

All DTOs carry money as decimal string plus currency, and a fact status; none carries an identifier
other than its masked `last4`.
