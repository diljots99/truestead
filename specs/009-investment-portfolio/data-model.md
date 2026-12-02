# Data Model: Investment Portfolio (F06)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02 ([../002-account-management/data-model.md](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)`; **quantity** `NUMERIC(30,18)`; **price**
  `NUMERIC(24,8)`; **rate** `NUMERIC(20,10)`; **percent** `NUMERIC(9,6)`.
- `created_at` and `created_by` on every table. Tables marked **append-only** reject `UPDATE` and
  `DELETE` by trigger. Every change listed under "Audit" writes an audit record in the same
  transaction.
- References into other modules (ledger accounts and entries, documents, people, loans, obligations)
  are UUID columns with database foreign keys added by raw SQL in the migration, so the module never
  imports another module's models (Principle VII).

**No table stores a value, a balance, a remaining quantity, a return or an allocation.** These are
computed on read. Stored amounts are of three kinds only:

- **Facts copied from a document or entered by the owner**: transactions, charges, statement-stated
  values, owner estimates.
- **Posted ledger facts**: referenced by id, never copied.
- **Point-in-time evidence**: `LotAllocation` (the realised result that was posted) and
  `HoldingDiscrepancy` (what a statement said at the time).

---

## Shared reference data (not tenant-owned; read-only to the application role)

### Instrument

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| kind | enum `mf_scheme`, `stock`, `etf`, `reit`, `invit`, `sgb_series`, `nps_scheme`, `bond`, `foreign_stock`, `foreign_etf`, `crypto_asset`, `bullion_rate_basis` | |
| identifier_type / identifier | enum `isin`, `amfi_code`, `nse_symbol`, `bse_code`, `nps_scheme_code`, `ticker`, `crypto_symbol` + text | unique per (`identifier_type`, `identifier`) |
| name | text | |
| official_category | text null | for example the AMFI category; drives the class map |
| currency | char(3) | |
| exchange | text null | primary exchange; `NSE`, `BSE`, `NASDAQ`, … |
| quantity_decimals | smallint | registrar's or exchange's stated precision (display and gate) |
| face_value, issue_price, issue_date, maturity_date, interest_rate_pct, coupon_frequency | typed, null | bonds and SGBs |
| active | bool | |
| dataset_version | text | for example `instruments_v1` |

### PublishedPrice

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| instrument_id | UUID | |
| price_date | date | publication date |
| price | NUMERIC(24,8) | `> 0` |
| currency | char(3) | |
| source | enum `amfi`, `nse`, `bse`, `nps_trust`, `foreign_exchange_file`, `crypto_exchange` | |
| price_timestamp | timestamp null | crypto only: the published time (FR-013c) |
| source_payload_ref | text | file name and date |
| fetched_at | timestamp | |
| superseded_by_id | UUID null | corrections add a row |
| quarantined | bool | move above threshold; excluded until reviewed |

Unique on (`instrument_id`, `price_date`, `source`) where `superseded_by_id IS NULL`. Index
(`instrument_id`, `price_date` DESC).

### BullionRate

| Field | Type | Rules |
|---|---|---|
| metal | enum `gold`, `silver` | |
| purity | enum `24K`, `22K`, `18K`, `14K`, `999`, `925` | |
| rate_date | date | |
| per_gram | NUMERIC(24,8) | INR per gram |
| source, source_payload_ref, fetched_at, superseded_by_id, quarantined | as PublishedPrice | |
| derived_from_purity | enum null | set when computed from 24K by the purity factor |

### Other shared tables

- **AssetClassMap** (`official_category` → asset class, `dataset_version`), R9.
- **PurityFactor** (purity → fraction of 24K), R12.
- **PostOfficeRule** (scheme code, version, compounding rule, rate history with dates), R12.
- **BusinessCalendar** (date, is_working_day, source), for the stale rule (FR-014). Maintained yearly by the `load_business_calendar` command from the exchange holiday list (plan O-15); a date with no row is treated as a weekday unless Saturday or Sunday, and the freshness line says when the calendar was last updated.

---

## Ledger module additions (`pfm.ledger`, research R2, R3)

- System accounts: `SYS-REALISED-GAIN` (income), `SYS-INVEST-TRANSIT` (asset, "Investment cash in
  transit"), `SYS-UNTRACKED-FUNDING` (equity, "Funded from untracked source").
- Category nodes (`category_template_v3`): Income > Investment income > Dividend, Interest,
  Distribution; Income > Investment gains > Realised gain; Expense > Investment charges > Charges not
  capitalised.
- Posting templates: see "Posting templates" below.

---

## Investments module (`pfm.investments`)

### CustomInstrument

For instruments with no shared record (unlisted shares, peer-to-peer platforms, post-office
certificates, physical items' valuation basis, other).

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| kind | enum `unlisted_share`, `p2p_loan`, `invoice_discounting`, `post_office_scheme`, `other_manual` | |
| name | text | unique per tenant (case-insensitive) |
| currency | char(3) | |
| terms | JSONB | scheme code, rate, tenure, issuer; validated per kind by the domain |

### Holding

The household's position in an instrument or item, backed by a ledger account.

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| kind | enum `mutual_fund`, `stock`, `etf`, `sgb`, `physical_metal` (via MetalItem), `digital_metal`, `epf`, `ppf`, `nps`, `bond`, `reit_invit`, `crypto`, `foreign_stock_etf`, `p2p`, `post_office`, `unlisted_share`, `other_manual` | immutable |
| instrument_id | UUID null → Instrument | exactly one of `instrument_id` or `custom_instrument_id` is set, except kind `physical_metal`, which has neither and is described by `MetalItem.holding_id` (check constraint on `kind`) |
| custom_instrument_id | UUID null → CustomInstrument | |
| display_name | text | |
| currency | char(3) | immutable; equals the backing ledger account's currency |
| ledger_account_id | UUID | backing asset account; holds **cost** |
| account_ref_ciphertext / account_ref_last4 / account_ref_blind_index | bytea / text / bytea null | folio, demat client id, PRAN, UAN, PPF account number, wallet address or exchange account id (FR-031); AES-256-GCM per tenant, blind index keyed HMAC |
| account_ref_kind | enum null `folio`, `demat`, `pran`, `uan`, `ppf_account`, `wallet`, `exchange_account` | |
| tier | enum null `tier1`, `tier2` | NPS only |
| state | enum `active`, `closed` | `closed` when replayed quantity reaches zero and the owner or an import closes it; history stays |
| foreign_asset | bool | derived at create from instrument currency not INR and exchange outside India; owner can set |
| ledger_treatment | enum `ledger_started` , `opening_balance` | R3 / O-07; per transaction override on `InvestmentTransaction` |
| successor_holding_id | UUID null | merger or scheme change |

Unique on (`tenant_id`, `account_ref_blind_index`, `instrument_id`) where the index is not null (a
folio-scheme is one holding).

**Audit**: create, close, change of holders, foreign flag.

### HoldingInstrumentVersion (append-only)

Effective-dated instrument for a holding, for scheme mergers and name changes (edge case).

| Field | Type | Rules |
|---|---|---|
| holding_id, instrument_id | UUID | |
| effective_from | date | |
| reason | text | |

### InvestmentHolderShare (append-only; effective-dated)

Same shape and rules as F02 holding-share versions, with validation from `pfm.common.shares`
(research R10).

| Field | Type | Rules |
|---|---|---|
| holding_id | UUID | |
| effective_from | date | |
| person_id | UUID | |
| legal_pct, responsibility_pct | NUMERIC(9,6) | each set sums to exactly 100 per version |
| reason | text null | |

On every new version the module calls `accounts_port.set_parties` so F01 visibility follows.

### InvestmentTransaction (append-only)

A dated event on a holding. Corrections are made by a reversing row, never an edit.

| Field | Type | Rules |
|---|---|---|
| id, tenant_id, holding_id | UUID | |
| type | enum `purchase`, `sip_instalment`, `redemption`, `sale`, `switch_out`, `switch_in`, `dividend_payout`, `dividend_reinvest`, `interest_credit`, `contribution_employee`, `contribution_employer`, `bonus`, `split`, `merger`, `rights`, `coupon`, `maturity`, `call`, `distribution_interest`, `distribution_dividend`, `distribution_capital_repayment`, `crypto_transfer_out`, `crypto_transfer_in`, `p2p_repayment`, `p2p_default`, `p2p_write_off`, `withdrawal`, `reversal` | drives the posting template and cash-flow classification |
| trade_date | date | |
| settle_date | date null | |
| sequence | int | order within a date; replay order is (`trade_date`, `sequence`) |
| quantity | NUMERIC(30,18) null | units, shares, grams; null for pure-amount events |
| price | NUMERIC(24,8) null | per unit in the holding currency |
| gross_amount | NUMERIC(19,4) null | in the holding currency |
| net_amount | NUMERIC(19,4) null | gross adjusted by charges as the type requires (cost for buys, proceeds for sales, cash received for income) |
| ratio_num, ratio_den | int null | split, bonus, merger ratios |
| principal_amount, interest_amount | NUMERIC(19,4) null | P2P and bond repayments (split into principal and interest) |
| fx_rate_id | UUID null | F02 rate used for the INR figures, foreign holdings |
| ledger_treatment | enum `ledger_started`, `opening_balance` | per transaction |
| journal_entry_id | UUID null | the posted entry, or null while the transaction is staged for review |
| cash_leg_status | enum `pending_match`, `matched`, `funded_untracked`, `not_applicable` | R3 |
| counterpart_entry_id | UUID null | the bank line the match linked |
| source_document_id | UUID null | vault document |
| source_page, source_row | int null | provenance |
| natural_key | text | R11; unique per (`tenant_id`, `holding_id`, `natural_key`) |
| reader_id, reader_version | text null | import provenance |
| import_id | UUID null | F03 import |
| sip_plan_id | UUID null | |
| fact_status | enum `Verified`, `Derived`, `Inferred`, `Unknown` | latest status row per F01 pattern |
| reverses_id | UUID null | set on a reversal row |

Check constraints: quantity-bearing types require `quantity`; splits require both ratios; income
types have no `quantity`; amounts positive (direction is the type).

**Audit**: create, reverse, import, cash-leg match, funded-untracked.

### TransactionCharge (append-only)

| Field | Type | Rules |
|---|---|---|
| transaction_id | UUID | |
| kind | enum `brokerage`, `exchange_charge`, `stt`, `stamp_duty`, `gst`, `sebi_fee`, `exit_load`, `tds`, `other` | |
| amount | NUMERIC(19,4) | `>= 0` |
| treatment | enum `capitalised`, `reduces_proceeds`, `tax_paid_in_advance`, `expense` | by type: purchase charges capitalised; sale charges reduce proceeds; TDS to `SYS-TDS`; stamp duty on purchases capitalised (US1 scenario 3) |

### CorporateAction (append-only)

An announced action applied to a holding (a split affects every holding of the instrument); the
resulting transactions carry `corporate_action_id`.

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | |
| instrument_id | UUID | |
| kind | enum `split`, `bonus`, `merger`, `name_change`, `rights` | |
| effective_date | date | allotment date for bonus |
| ratio_num, ratio_den | int | for example 1:2 split = 2/1 units multiplier |
| new_instrument_id | UUID null | merger or name change |
| source_note | text | owner's reference or document link |

### Derived, not stored (domain read models)

- **Position / Lot / LotAllocation preview**: from `replay(transactions)`.
  - **Lot**: acquisition date, units, cost per unit, cost (native; INR for foreign), remaining units,
    holding period, bonus flag. Never persisted.

### LotAllocation (append-only; point-in-time evidence of posted gains)

Persisted only when a sale or redemption is posted, so the realised gain posted to the ledger and the
detail F14 needs stay linked.

| Field | Type | Rules |
|---|---|---|
| sale_transaction_id | UUID | |
| acquisition_transaction_id | UUID | the lot's origin |
| acquisition_date | date | |
| units | NUMERIC(30,18) | units taken from the lot |
| cost | NUMERIC(19,4) | native currency |
| proceeds | NUMERIC(19,4) | share of net proceeds |
| realised_gain | NUMERIC(19,4) | proceeds − cost |
| cost_inr, proceeds_inr, price_effect_inr, currency_effect_inr | NUMERIC(19,4) null | foreign holdings |
| holding_period_days | int | |
| superseded_by_batch | UUID null | set when a re-allocation reverses it (R5) |

### StatedValue (append-only)

| Field | Type | Rules |
|---|---|---|
| holding_id | UUID | |
| as_of | date | |
| amount | NUMERIC(19,4) | |
| currency | char(3) | |
| source_kind | enum `statement`, `provider`, `owner_estimate` | maps to status Verified, Verified, Inferred |
| document_id | UUID null | |
| basis_note | text null | required for `owner_estimate` (US8 scenario 2) |

**Audit**: every owner estimate and override (FR-030).

### MetalItem

| Field | Type | Rules |
|---|---|---|
| tenant_id, holding_id | UUID | one holding per item, backed by its own ledger account |
| metal | enum `gold`, `silver` | |
| description | text | |
| weight_grams | NUMERIC(18,6) | `> 0` |
| purity | enum `24K`, `22K`, `18K`, `14K`, `999`, `925`, `other`, `unknown` | `unknown` makes value Unknown |
| purity_per_mille | smallint null | for `other` |
| purchase_date | date null | null for inherited items |
| cost | NUMERIC(19,4) null | null means cost Unknown |
| making_charges | NUMERIC(19,4) null | within cost |
| invoice_document_id | UUID null | |
| location_note | text null | |
| sold_at | date null | blocked while a pledge is open |

### PledgeLink (append-only rows; current when not closed)

| Field | Type | Rules |
|---|---|---|
| metal_item_id | UUID | |
| loan_id | UUID | F05 loan; FK by raw SQL |
| from_date | date | |
| to_date | date null | set by a closing row |
| closes_pledge_id | UUID null | |

### RetirementAccount

| Field | Type | Rules |
|---|---|---|
| holding_id | UUID | |
| scheme | enum `epf`, `ppf`, `nps` | |
| opened_on | date null | PPF maturity derived from it (15 FY years) |
| maturity_or_vesting_date | date null | owner-entered where not derivable; extension recorded as a new row |
| establishment_name | text null | EPF |
| nps_retirement_age | smallint null | default 60 |
| last_statement_date | date null | the as-of of the latest confirmed balance |

### SipPlan

| Field | Type | Rules |
|---|---|---|
| holding_id | UUID | |
| amount | NUMERIC(19,4) | |
| day_of_month | smallint | 1–31 |
| paying_account_id | UUID null | F02 financial account |
| start_date | date | |
| end_date | date null | |
| status | enum `detected`, `active`, `paused`, `ended` | |
| origin | enum `owner`, `detected` | detected plans await owner confirmation |
| obligation_id | UUID null | F10 |

State transitions: `detected → active` (confirmed), `active ↔ paused`, `active|paused → ended`.

### HoldingDiscrepancy

| Field | Type | Rules |
|---|---|---|
| holding_id | UUID | |
| source_document_id | UUID | the statement |
| as_of | date | |
| statement_quantity | NUMERIC(30,18) | |
| platform_quantity | NUMERIC(30,18) | at that moment |
| status | enum `open`, `resolved_by_transaction`, `statement_wrong`, `dismissed_with_reason` | |
| resolution_note | text null | required for the last two |

An open discrepancy blocks a holding being shown as "matches its statement" and is listed on the
Discrepancies screen.

### TargetAllocation (append-only; effective-dated)

| Field | Type | Rules |
|---|---|---|
| tenant_id, effective_from | | |
| asset_class | enum (the ten classes) | |
| percent | NUMERIC(9,6) | each version sums to exactly 100 |

### AllocationSplit (append-only; effective-dated)

For hybrid funds the owner splits explicitly (R9): `holding_id`, `effective_from`, `asset_class`,
`percent`; each version sums to 100.

### Settings (per tenant)

`stale_working_days` (default 5, FR-014), `unmatched_leg_days` (default 7), `price_move_quarantine`
thresholds, `default_view` (`responsibility` or `legal`).

---

## Relationships

```text
Instrument 1─* PublishedPrice            CustomInstrument ─┐
Holding *─1 Instrument | CustomInstrument; MetalItem 1─1 Holding (physical_metal only)      │
Holding 1─1 ledger account (cost)                          │
Holding 1─* InvestmentTransaction 1─* TransactionCharge ───┘
InvestmentTransaction 0..1─1 JournalEntry; 0..1─1 counterpart bank entry
InvestmentTransaction (sale) 1─* LotAllocation
Holding 1─* InvestmentHolderShare (versions)  ──▶ accounts_port.set_parties
Holding 1─* StatedValue; 1─* HoldingDiscrepancy; 0..1─1 RetirementAccount; 0..1─1 SipPlan
MetalItem 1─* PledgeLink ─▶ loan (F05)
Tenant 1─* TargetAllocation; 1─* AllocationSplit
every change ─▶ AuditRecord
```

---

## Posting templates (one per accounting event, Principle VII)

`T` = `SYS-INVEST-TRANSIT`, `H` = the holding's ledger account, `G` = `SYS-REALISED-GAIN`.

| Template | Lines (side → account) |
|---|---|
| investment_purchase | D H (cost incl. capitalised charges) / C T |
| investment_sale | D T (net proceeds) / D G (loss) or C G (gain) / C H (FIFO cost) |
| investment_income | D T (net received) / D `SYS-TDS` (TDS) / C income category (gross) |
| investment_switch | D H(new) (redeemed amount) / D G (loss) or C G (gain) / C H(old) (FIFO cost); no T line |
| investment_capital_repayment | D T / C H (reduces cost; REIT/InvIT, bond part-redemption) |
| investment_transfer_between_holdings | D H(dest) / C H(source) at lot cost; lots move with their dates |
| investment_write_off | D G (loss) / C H (P2P default or write-off) |
| investment_opening | D H / C Opening balance equity (events before the ledger start date) |
| investment_untracked_funding | D T / C `SYS-UNTRACKED-FUNDING` (or Opening balance equity before the ledger start) |
| cash-leg match | F01 reclassification of the bank line to T, `Derived`, linked to the investment entry |
| re-allocation | reversal of the original realised-gain entries plus new `investment_sale` postings, one atomic batch |
| bonus, split, merger, name change | no posting (units and cost per unit change; total cost unchanged) |
| EPF/PPF/NPS contribution | `investment_purchase` (employee or employer share); interest credit `investment_income` |

Foreign holdings: the lines are in the holding currency; INR figures are derived through `fx_rate_id`
(R13).

---

## Cash-flow classification (used by returns, R8)

| Transaction type | External cash flow? | Sign (investor view) |
|---|---|---|
| purchase, sip_instalment, rights, contribution_employee, contribution_employer, p2p disbursal | yes | outflow (net cost) |
| redemption, sale, maturity, call, withdrawal, p2p_repayment | yes | inflow (net proceeds) |
| dividend_payout, coupon, distribution_*, interest_credit paid out | yes | inflow |
| dividend_reinvest | yes (inflow and outflow, same date) | nets to zero |
| interest credited inside EPF/PPF/NPS balance, bonus, split, merger, switch (both legs) | no | internal |
| crypto transfer between own holdings | no | internal |

---

## Validation rules (domain)

- Replayed quantity never negative at any point; a sale larger than the open quantity is rejected
  (manual) or sent to review (import).
- A switch has two linked transactions with equal amounts.
- Pledged item: sale, transfer or deletion refused.
- Foreign holding: price and costs in the holding currency; INR figures require a rate or are Unknown.
- Owner-estimate `StatedValue` requires a basis note.
- Purity `unknown` or missing price: value Unknown; cost null: gain Unknown.
- Share versions sum to exactly 100 for each of legal and responsibility.
- Identifier fields are write-once ciphertext; any display path reads `last4` only.
