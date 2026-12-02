# Research: Investment Portfolio (F06)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17) and F02's (`specs/002-account-management/research.md`)
still apply: versions, tenancy, audit, idempotency, re-authentication, documents, fact status, dates,
the frontend stack and the test strategy are not repeated here.

**Naming note.** The spec uses catalogue numbers (F06 Investments, F05 Loans, F10 Obligations, F03
Ingestion, F09 Document vault). Their spec directories are: F06 = `009`, F05 = `007`, F10 = `008`,
F03 = `004`, F09 = `003`, F14 Tax = `016`. This plan uses the catalogue numbers in prose and the
directories in links.

**Source-verification note.** Price and statement sources are named by publisher and file kind. Exact
URLs, file layouts and licence terms are checked in the first implementation task for each adapter
(a spike with a stored sample) and recorded in the adapter's README. Where a source cannot satisfy a
requirement, the plan says so and records the owner-approved fallback (O-02, O-03, O-04).

---

## R1. Module placement

- **Decision**: A new `pfm.investments` module (domain, application, infrastructure, api) owns
  instruments, holdings, investment transactions, corporate actions, valuations, prices, metal items,
  retirement accounts, SIPs, target allocations and import adapters. It follows the F02 layout. The
  constitution lists `investments` as a module.
- **Rationale**: Investments have their own vocabulary (lots, units, NAV, XIRR) and change for
  different reasons from accounts and the ledger. One module keeps FIFO, returns and valuation in one
  place (KISS, DRY).
- **Alternatives considered**: extending `pfm.accounts` (accounts are bank-style, balance-proven by
  statement; investments are unit-proven and price-valued, so they would pollute each other); one
  module per asset type (the lot, return and valuation rules are shared; splitting would duplicate
  them).

## R2. Integration with the ledger: cost lives in the ledger, value never does

- **Decision**:
  - Every holding is backed by one ledger **asset** account (`accounts_port.create_backing_account`,
    reused from F02) whose balance is the holding's **cost basis** (remaining lots' cost). Foreign
    holdings use a ledger account in the holding's currency.
  - **Market value and unrealised gain are never posted.** They are computed on read from units ×
    published price (Principle II: a value is a derived view, not a transaction).
  - **Realised gain or loss is posted** at each sale or redemption to a new system account
    `SYS-REALISED-GAIN` (income side: credit for gain, debit for loss), so profit and loss and the
    cash flow reconcile. The lot detail stays in `pfm.investments` for F14.
  - Ownership shares (`set_parties`) reuse F02's `accounts_port` function so F01 visibility works
    unchanged.
  - New posting templates in `ledger.domain.templates` (one per event, Principle VII):
    `investment_purchase`, `investment_sale`, `investment_income` (dividend, interest, coupon, with
    TDS), `investment_switch`, `investment_capital_repayment`, `investment_transfer_between_holdings`
    (crypto wallet to wallet, lots keep their dates), `investment_write_off`, `investment_opening`
    (see R3). See [data-model.md](data-model.md) for the lines of each.
  - Ledger additions: system accounts `SYS-REALISED-GAIN` and `SYS-INVEST-TRANSIT` (see R3); new
    category nodes `Income > Investment income > Dividend`, `Interest`, `Rent-like distributions`
    (REIT/InvIT), `Income > Investment gains > Realised gain`, and `Expense > Investment charges >
    Brokerage and charges` (used only when a charge cannot be capitalised, see R5). Delivered as
    `category_template_v3`, added to existing tenants by a data migration that only adds nodes.
- **Rationale**: Keeps the ledger the only home of financial facts (Principle I) while holding the
  valuation as a labelled computation. Cost in the ledger gives the balance-sheet "investments at
  cost" for free; the valuation overlay gives net worth (F07) the market figure with its status.
- **Alternatives considered**: posting mark-to-market adjustments to the ledger (turns derived values
  into fake transactions, makes every historical valuation a posted entry, and contradicts "no
  invented transactions"); keeping investments entirely outside the ledger (breaks the double-entry
  guarantee for purchases and income and the "transfers are not spending" rule, SC-004).

## R3. The cash leg of purchases, sales and income (no double counting)

- **Decision**: An investment import posts the **holding side only** and puts the cash side in a new
  system account, **Investment cash in transit** (`SYS-INVEST-TRANSIT`):
  - Purchase: debit holding (cost incl. charges), credit in-transit.
  - Sale: debit in-transit (net proceeds), debit/credit realised gain, credit holding (FIFO cost).
  - Dividend with TDS: debit in-transit (net received), debit `SYS-TDS` (TDS), credit dividend income
    (gross).
  - The bank line arrives separately from F03 (as expense or income, usually uncategorised). The
    investments application then proposes a **cash-leg match** to that bank line. On confirmation
    the bank line is **reclassified** (F01 reclassification, never an edit) to in-transit, so
    in-transit nets to zero and the bank line stops counting as spending or income. This is the same
    pattern F02 uses for own-account transfers.
  - Matching reuses F02's matching rules through a new public function on `accounts.application`
    (candidate pairs by amount, date window and references); investments supplies the investment
    side. Auto-link only when there is a single candidate with an exactly equal amount and date
    within the window (F02 R-rule); everything else is a proposal.
  - **Cash legs with no tracked bank line** (the household bought from an account it does not track,
    or the event predates the ledger start date): the owner chooses a disposition: "funded from an
    untracked source" (posts to opening-balance equity for events dated before the ledger start,
    or to a new `SYS-UNTRACKED-FUNDING` equity account after it, visible as a gap) or "wait for the
    bank statement". Never silently dropped. See O-07.
  - A visible **Unmatched investment cash legs** list shows in-transit items older than N days
    (setting, default 7).
- **Rationale**: The holding is a fact from the CAS even if the bank statement is not imported yet
  (Principle III); the bank line is a fact from the bank. Both stay true, and matching joins them.
  Until matched, income can appear twice (once as uncategorised bank credit, once as dividend
  income). That window is visible, listed and short; the alternative hides the investment fact.
- **Alternatives considered**: posting only when the bank line exists (the CAS would not post for
  months when a bank statement is missing, and holdings would be wrong); debiting the bank account
  directly from the CAS (invents a bank transaction the bank has not shown, and double-posts when the
  bank statement arrives); treating purchases as expenses and fixing in reports (violates FR-003).

## R4. Quantities and precision

- **Decision**: Quantities are `NUMERIC(30,18)` (crypto needs 18 decimals; fund units 3–4). Prices
  are `NUMERIC(24,8)`. Money is `NUMERIC(19,4)` plus currency. Rates (FX) are `NUMERIC(20,10)` as in
  F02. Every instrument and holding has a `quantity_decimals` (the registrar's or exchange's stated
  precision) used only for **display** and for the import gate's "exactly to the units' stated
  decimals" check; storage and arithmetic keep full precision. Money is rounded `ROUND_HALF_UP` to
  2 places only at the final step of a valuation or posting (FR-004; spec US2 scenario 1: 1,234.567 ×
  45.6789 = ₹56,393.66).
- **Rationale**: FR-004 and Money & Ledger Rules; one wide type avoids per-asset migrations.
- **Alternatives considered**: per-type scales (more migrations, no accuracy gain); integers of
  smallest unit (awkward for NAV × units and for display).

## R5. Lots, FIFO and corporate actions: a deterministic replay

- **Decision**: Lots and positions are **derived by replaying a holding's transactions** in order of
  (`trade_date`, `sequence`) through a pure domain function `replay(transactions) → lots,
  allocations, position`. Nothing about remaining units is stored as a mutable column.
  - Purchase, SIP, rights, reinvestment and bonus create lots (bonus at zero cost, dated at
    allotment). Purchase charges are added to lot cost; sale charges reduce proceeds (FR-009,
    US3 scenario 2). Charges are stored as separate `TransactionCharge` rows so they stay visible.
  - Sales, redemptions and the outgoing side of switches consume lots first-in-first-out and produce
    `LotAllocation` rows (the realised gain per lot with the lot's date, for F14).
  - A split or bonus is a `corporate_action` transaction with a ratio: it multiplies each open lot's
    units and divides its cost per unit, keeping lot dates and total cost (FR-010). A merger or name
    change is a transaction that changes the holding's instrument from a date, lots kept. Rights are
    ordinary purchases.
  - **Persisted allocations**: when a sale is posted, its allocations are persisted with the journal
    entry (the realised gain was posted from them). If a back-dated transaction changes the FIFO
    result of later sales (a CAS imported out of order), the system computes the new allocation and
    shows a **re-allocation proposal**: reverse and re-post the affected realised-gain entries as one
    atomic, audited operation. It never edits posted rows; a locked period blocks the re-post and
    sends the case to review (Principle II, F01 R-periods).
  - **Switches** are a redemption (realised gain) and a purchase at the redeemed amount, linked as one
    event with no bank movement (edge case).
  - Demergers and spin-offs are not in the spec (O-12).
- **Rationale**: Replay is simple to prove (property tests: units never negative, total cost
  conserved by splits and bonuses, FIFO consumes oldest first, replay is idempotent), has no stored
  state to drift, and makes any historical date reproducible (FR-018, SC-006).
- **Alternatives considered**: stored mutable lot rows with `remaining_units` (drift risk, and every
  back-dated import would need in-place edits); LIFO or average cost (spec assumes FIFO; F14 applies
  tax rules on top; average cost is a F14 concern for some instruments, noted in O-11).

## R6. Prices: complete published files, stored as shared reference data

- **Decision**:
  - Prices live in a shared, read-only **`published_price`** reference table (not tenant-owned):
    `instrument_id`, `price_date`, `price`, `currency`, `source`, `fetched_at`, `source_payload_ref`,
    `superseded_by_id`. Corrections add a row; nothing is edited (as F02 `ExchangeRate`).
  - **Sources are fetched as complete files, never per-instrument** (FR-017): the AMFI daily NAV file
    (all schemes); the exchange end-of-day file for NSE, with BSE as a fallback for BSE-only
    securities; the NPS Trust/PFRDA NAV file for pension fund schemes; a recognised bullion
    association's published gold and silver rates per gram (IBJA is the likely publisher, O-02). The
    fetch is a plain GET of a public file with no cookies, no identifiers and no query that depends
    on the household. Filtering to held instruments happens locally after download.
  - **What is kept**: for tables that would otherwise grow without bound (about 15,000 AMFI schemes),
    only prices for instruments **held by some tenant** (plus a small configurable watch window of
    the last 10 working days for all) are kept long term. When a new instrument becomes held, history
    for it is back-filled from the same complete-file family (AMFI offers date-range history in bulk,
    and the exchanges publish past files). See O-03 for the back-fill gap.
  - **Statement-stated prices** (the NAV printed on a CAS transaction or valuation line) are stored
    as `StatedValue` rows in the tenant's data, with status **Verified**, source = the CAS, and never
    merged into the shared official table (R7).
  - Adapters implement one port, `PriceSource.fetch(date) → list[PriceRecord]`, so a source can be
    replaced without touching domain code. Each adapter has a stored anonymised sample file for
    golden-file tests; CI never calls the internet (Principle IX).
  - Scheduling: a Celery beat job runs after each source's expected publication time and retries until
    published; a missed day is simply absent (the "latest on or before" rule covers it; FR-014).
- **Rationale**: Complete files reveal nothing about the household (SC-008 is checked by asserting
  every outbound request URL and body contains no instrument identifier from tenant data). Shared
  reference prices serve many tenants later (Principle XI).
- **Alternatives considered**: per-instrument price APIs (a request for a specific ISIN or symbol
  discloses the holding; rejected by FR-017); commercial data vendors (a key and a third party that
  sees queries; not in the owner's decisions); scraping price-aggregator websites (no official
  status, fragile, and per-instrument).

## R7. Valuation computed on read, with statuses

- **Decision**: `valuation(holding, as_of)` is a pure function over: lots (R5), the latest official
  price on or before `as_of` (R6), or a `StatedValue` (statement-stated or owner estimate), or a
  derived rule (R12). It returns amount, status, source, price date and a `stale` flag when the price
  is more than 5 working days old (working days per the Indian business calendar kept as shared
  reference data, updated yearly by `load_business_calendar` from the exchange holiday list, O-15; weekends and listed trading holidays). Precedence when more than one exists for the
  same date: a statement-stated value **dated exactly `as_of`** (Verified) over an official price
  (Derived), over an owner estimate (Inferred); otherwise the newest source on or before `as_of`
  wins, ties broken in that order. Statuses: **Verified** (statement-stated), **Derived** (units ×
  official price; bonds at face plus accrued interest; post-office schemes at principal plus
  contractual accrual), **Inferred** (owner estimate), **Unknown** (no usable price or no purity).
  "Stale" is a flag on the value, not a status.
  - A holding with `Unknown` value is excluded from market-value totals, and each total carries
    `unvalued_count` and the list (FR-015, US2).
  - Cost basis and market value are always two separate fields; no endpoint returns a "value" that
    mixes them (FR-012).
  - Historical valuations reuse the same function with a past `as_of`; prices are immutable
    (superseding rows are dated by `fetched_at`; the function selects by `price_date` and the
    non-superseded row as of the request's `knowledge_date`, default now), so repeated computation is
    identical (FR-018, SC-006).
- **Rationale**: One function for every view (net worth, returns, allocation) avoids divergent
  numbers (DRY). Precedence rules are explicit so tests can pin them.
- **Alternatives considered**: caching stored valuations per day (a second copy of a fact; invalidation
  bugs; only add a read cache later if SC-007 needs it).

## R8. XIRR, CAGR and absolute return without floats

- **Decision**: Pure domain module `returns` using `decimal.Decimal` only.
  - **Cash flows** are **external** flows between the holding and the owner's other money:
    purchases, SIP instalments, contributions (outflow); sale/redemption proceeds net of charges,
    dividends, coupons and interest **paid out** (inflow). Interest or dividends that stay inside the
    holding (EPF/PPF interest; dividend reinvested) are not flows: the reinvested dividend is an inflow
    and an outflow on the same day, which nets to zero, so it is recorded as both.
  - **XIRR**: solve Σ cf_i / (1+r)^((d_i − d_0)/365) = 0 (actual/365, the Excel convention) with
    `Decimal` power and a bracketed solver: Newton from a first guess, falling back to bisection on
    [−0.9999, 1000]. Fixed precision of 28 digits; stop when |r_{n+1} − r_n| < 1e-12 or 200
    iterations. When the cash flows have no sign change, or the solver does not converge, the result
    is **Unknown** with the reason, never a guess.
  - **CAGR**: (End / Start)^(365 / days) − 1, using the same actual/365 convention, for holdings with
    one investment flow. **Absolute return**: (End value + inflows − outflows) / outflows. The spec's
    CAGR example (₹1,00,000 → ₹1,40,000 over 3 years = 11.87%) holds for 1,095 days; across a leap
    year the actual/365 result differs slightly and the screen shows the dates and day count used.
  - **Period returns**: start value from a published price on or before the period start (US4
    scenario 3), entered as an outflow on the start date; flows inside the period; end value as an
    inflow on the end date. A missing start or end value makes the period return Unknown.
  - **Aggregates** (asset class, portfolio): pooled cash flows of the **valued** holdings only, with
    unvalued holdings listed in a note (US4 scenario 4).
  - **Foreign holdings**: the same function runs on INR flows (flows converted at each date's rate,
    end value at the valuation-date rate) and on native-currency flows (FR-013b).
  - **Independent oracle in tests**: a second solver written differently (plain bisection on
    `fractions.Fraction`-exact discount factors) plus the third-party `pyxirr` package as a
    **test-only** dependency under `tests/oracles/` (floats permitted there only; the float lint is
    scoped to `pfm/`). Agreement to 0.01 percentage points (SC-002), with Hypothesis generating flow
    sets.
- **Rationale**: The constitution bans floats in money paths; Python's `Decimal` supports `ln`, `exp`
  and non-integer powers. Returns are ratios, not money, but they are derived from money and shown
  with it, so staying exact avoids a float entering through a side door.
- **Alternatives considered**: `scipy.optimize` or `numpy-financial` at runtime (floats, a heavy
  dependency, silent non-convergence); Newton alone (diverges on pathological flows).

## R9. Asset-class mapping and hybrid funds

- **Decision**: A shared reference table `asset_class_map` maps each instrument's official category
  (AMFI scheme category; exchange series; instrument type) to the spec's asset classes: equity, debt,
  hybrid, gold, silver, deposits, retirement schemes, REIT/InvIT, crypto, other (FR-025). Hybrid funds
  map to **hybrid** and stay there unless the owner records an `AllocationSplit` for that holding
  (percentages that sum to 100, effective-dated, audited). Gold and silver ETFs map by category (gold
  ETF to gold). Unmapped categories go to **other** with a visible "category not mapped" note rather
  than a guess (Principle I).
- **Rationale**: Official categories are facts; the mapping is versioned reference data (Principle XI).
- **Alternatives considered**: splitting hybrids by the fund's disclosed equity share (not published in
  a form the platform can fetch, and a guess presented as fact); letting the owner pick a class per
  holding only (loses the default from the official category).

## R10. Responsibility shares for holdings

- **Decision**: Investment holdings carry effective-dated, append-only holder and responsibility
  shares exactly like F02 accounts (legal shares, responsibility shares, both sum to 100%, owner
  shares allocated with the largest-remainder allocator in `pfm.common.allocation`). Because the
  F02 share-version tables are keyed to `FinancialAccount`, F06 uses its own tables
  (`InvestmentHolderShare`) with the **same validation code**, which moves from
  `accounts.domain` to a new shared kernel `pfm.common.shares` (a small F02 refactor, called out in
  the plan's dependencies). Allocation views default to responsibility share, with a legal-ownership
  toggle, and mark items held in someone else's name (Principle I, US7 scenario 5). CAS holders as
  stated on the folio are proposed as the legal holders (US1 scenario 5) for the owner to confirm
  responsibility; until confirmed, responsibility defaults to legal.
- **Rationale**: Reuse of the validation (DRY) without importing another module's models
  (Principle VII).
- **Alternatives considered**: reuse F02's tables by making investment holdings `FinancialAccount`
  rows (they are not accounts: no statements, no coverage map, no reconciliation of balances in the
  F02 sense); duplicate validation (violates DRY).

## R11. Statement import: using F03's pattern with unit-based gates

- **Decision**: F06 plugs into F03's pipeline (vault → reader → verification gate → review queue →
  posting) as a set of **statement kinds**: `cas_mf`, `cas_demat`, `epf_passbook`, `nps_statement`,
  `broker_tradebook`, `broker_holdings`, plus household readers for other formats. F06 supplies, per
  kind: the reader (built-in or household declarative reader), a **unit/balance gate**, and a posting
  adapter that turns verified lines into investment transactions and journal entries in one atomic
  step.
  - Gates (FR-006): per folio-scheme, opening + added − removed = closing units exactly at the stated
    decimals (any failure sends the whole statement to review and posts nothing); for EPF and PPF,
    opening + contributions + interest − withdrawals = closing balance; for broker tradebooks,
    per-security quantity chain; for holdings statements, no gate but a **comparison** (FR-007).
  - **Dependency on F03**: F03's plan must expose a `register_statement_kind(reader_set, gate,
    posting_adapter)` extension point and let the gate be a plugin (its own gate is money-balance
    based). This plan states the contract it needs ([contracts/ingestion-port.md](contracts/ingestion-port.md))
    and F03 provides it (owner decision 2 Dec 2026, O-01); F03's plan is amended to match.
  - **CAS reader**: a built-in reader for the CAMS/KFintech consolidated statement (mutual funds) and
    the NSDL/CDSL consolidated statement (demat), run on F03's PDF text layer. The password is the
    owner's saved or entered one (F09, stored only on opt-in). The reader is deterministic and
    versioned; golden-file tests use anonymised CAS PDFs. An existing open-source CAS parser
    (`casparser`) is evaluated in the CAS spike as a **test oracle**, not as a runtime dependency,
    because every reader must be a versioned deterministic definition that records page and row
    provenance (Principle II) and be reproducible by F03's reader rules.
  - **Household readers are data, not code**: broker and other formats are declarative reader definitions stored per household and versioned (F03 FR-009f), created by the owner's assistant through the connector. The repository ships only the built-in readers (CAS, EPF, NPS) and a sample household reader as a **test fixture**.
  - **Provenance**: each transaction stores the document id and the page and row (or field path).
  - **De-duplication and overlap** (US1 scenario 4): a transaction's **natural key** is
    (holding, trade date, type, quantity, amount, source reference where the source gives one, such as
    a CAS transaction narration hash or a broker trade or order id). Overlapping statements recognise
    existing rows by the key and only add the new ones; a near-match (same date and type, different
    amount) goes to review, never silently merged.
  - **Holdings statements** (FR-007): a quantity difference between a holdings statement or a CAS
    closing unit balance and the platform's replayed quantity creates a `HoldingDiscrepancy` that
    stays open until the owner resolves it by adding the missing transaction, confirming the statement
    is right (which then requires a transaction), or recording a reason. The platform never writes an
    adjustment transaction on its own.
  - **EPF/NPS**: EPF passbook (UAN-keyed, monthly employee/employer/pension-share contributions and
    the annual interest line) and NPS statement (PRAN, Tier I and II, units and NAV per scheme) have
    built-in readers on the same pattern. PPF has no standard electronic statement across banks: PPF
    transactions come from the bank's passbook export where it is an F03 statement, or manual entry
    (FR-008); see O-08.
  - **Manual entry** (FR-008) is available for every holding and transaction type, through the same
    posting adapter and the same gate for the single transaction (units must stay non-negative, FIFO
    must be satisfiable).
- **Rationale**: One pipeline, one review queue, one reader-versioning rule (DRY), and the same
  safety property: nothing posts on a failed gate.
- **Alternatives considered**: a separate investments importer (duplicates vault, review, dedup and
  reader versioning); AI-first reading (non-deterministic; allowed only as F03's opt-in path, gated).

## R12. Valuation rules by asset type

- **Decision**: One `ValuationRule` per holding kind, selected by `holding.kind`:

  | Holding kind | Market value | Status | Notes |
  |---|---|---|---|
  | Mutual fund | units × AMFI NAV on or before date; CAS-stated value on the CAS date | Derived / Verified | NAV date shown |
  | Stock, ETF, REIT, InvIT | quantity × exchange close | Derived | NSE primary, BSE fallback; instrument has a `primary_exchange` |
  | Foreign stock/ETF | quantity × own-exchange close, in native currency; INR via dated rate | Derived | R13 |
  | SGB | exchange close if traded that day, else quantity × gold rate for 24K (a bond price may not exist for illiquid series) | Derived | the rule used is shown |
  | Physical gold or silver | weight × purity factor × rate per gram of the matching purity, metal content only (FR-016) | Derived | purity unknown makes value Unknown |
  | Digital gold or silver | provider's stated value (a `StatedValue`) when one exists for the date, else grams × market rate | Verified / Derived | source stated |
  | EPF, PPF | balance as of the passbook or statement (the ledger balance when every posting is proven to the statement) | Verified | as-of date shown; no accrued-interest guess (FR-024) |
  | NPS | units × scheme NAV on or before date, per Tier and scheme | Derived | statement value when stated |
  | Bond, debenture (traded) | exchange close | Derived | |
  | Bond, debenture (not traded) | face value + accrued interest by coupon schedule | Derived | label "face value plus accrued interest" |
  | Crypto | quantity × a recognised exchange's published price, source and timestamp stored | Derived | R6, O-04 |
  | Peer-to-peer, invoice discounting | outstanding principal from the platform's statement, less defaults | Verified | |
  | Post-office schemes (NSC, KVP, SCSS) | principal + contractually accrued interest by the scheme's published rules | Derived | rule version stored; a rule table is shared reference data |
  | Unlisted shares, other | owner's valuation with date and basis; else cost labelled "at cost" | Inferred | never presented as market value |

  Rates are `NUMERIC(24,8)` per gram, per purity (24K, 22K, 18K; silver 999 and 925). A purity factor
  table (22K = 22/24 of 24K, and so on) is used only when the publisher gives a rate for 24K only; the
  factor and its source are shown.
- **Rationale**: Each rule mirrors an FR, and each states what the owner sees as the source.
- **Alternatives considered**: a generic "price × quantity" for everything (loses gold's metal-only
  rule, the bond accrual rule and retirement balances).

## R13. Foreign holdings and the price/currency split

- **Decision**: A foreign holding keeps cost, price and quantity in its own currency; its backing
  ledger account is in that currency. Each lot stores native cost and the **INR rate used at purchase**
  (latest F02 rate on or before the trade date, with that rate's date shown), giving an INR cost
  (Derived). Market value in INR = native value × rate on or before the valuation date. For any lot
  (and for realised sales at the sale date):

  - INR gain = V·r₁ − C·r₀ (V = native value or proceeds, C = native cost, r₀ = rate at purchase,
    r₁ = rate at valuation or sale);
  - **price effect** = (V − C)·r₀;
  - **currency effect** = V·(r₁ − r₀).

  The two add up exactly to the INR gain (rounded once at the end, with the rounding remainder
  assigned to the price effect so the parts always sum to the total).
  A missing price or rate makes the INR value Unknown. Exchange rates come from F02's ECB-based
  `ExchangeRate` table (so only the ~30 currencies the ECB publishes are supported; others require
  an owner-entered rate labelled as such, O-05).
  - **Foreign-asset reporting (FR-013b)**: holdings and lots carry `foreign_asset = true`. F06 exposes
    a read model for F14 (`foreign_asset_statement(calendar_year)`) with opening value, closing
    value, acquisition cost and date, sale proceeds and **peak value in the year where daily prices
    exist**. What the rules require exactly belongs to the F14 spec (O-06).
  - Remittance of the purchase money is a F02 currency-exchange or transfer; F06 records the purchase
    in the foreign currency and matches the cash leg like R3.
- **Rationale**: The split is exact and explainable, which Principle II needs. Using F02's rates keeps
  one source of exchange rates.
- **Alternatives considered**: ordering the split the other way (currency effect on cost, price effect
  at the new rate) gives a different but equally valid split; the chosen order follows how most
  investors reason ("what did the asset do in its own currency, then what did the rupee do on the
  value") and was confirmed by the owner on 2 Dec 2026 (O-05); average-rate conventions (not published for
  the ECB data, and not needed).

## R14. Gold, silver and pledges

- **Decision**:
  - `MetalItem` rows for physical gold and silver (description, metal, weight in grams, purity,
    purchase date, cost incl. making charges, invoice document link to F09, location note, holders).
    Making charges stay in cost as a separate field so they are visible within it (US5 scenario 1).
    Weight is `NUMERIC(18,6)` grams. Purity is an enum (24K/22K/18K/14K, silver 999/925/other) plus a
    free purity-per-mille for others; **purity unknown** means value Unknown (edge case).
  - **Inherited item with unknown cost**: cost is Unknown; gain Unknown; value still computed from
    weight and purity. Unknown is stored as null with a status, never 0.
  - Digital gold and silver are holdings in grams per provider, with `StatedValue` from the provider
    where available.
  - **Pledge**: `PledgeLink(metal_item_id, loan_id, from_date, to_date)` is owned by F06 and written
    through `investments.application.pledge_items(...)`, called by F05's gold-loan screens. F06 only
    stores the loan's id (a UUID with a database foreign key added by raw SQL, as F02). A pledged item
    stays in the owner's assets, is flagged "pledged, not freely available", and an item with an open
    pledge cannot be marked sold or transferred (domain rule). F05 reads `pledge_status(loan_id)` and
    `pledged_items_value(loan_id, as_of)` for its loan-to-value ratio, so F05 never reads F06 tables.
  - **SGB**: instrument with series, issue date, maturity, issue price, interest rate 2.5% on the issue
    price, half-yearly credit dates. F06 generates **expected interest credits** from those terms (a
    projection labelled with its rule) and matches arriving bank credits to them (amount and date
    window); the matched credit is reclassified to Investment income with a link to the holding
    (R3 pattern). Redemption at maturity is a sale with proceeds into the bank (transfer) and the
    gain realised. Exchange-traded SGB sales are ordinary sales.
- **Rationale**: Pledging is a relationship owned by the asset side; F05 owns the loan side.
- **Alternatives considered**: F05 owning the pledge table (F05 would then need F06 internals for
  valuation); storing pledge as a flag on the item (loses history and the loan link).

## R15. SIPs and F10 obligations

- **Decision**: `SipPlan` (holding or instrument, amount, day of month, paying account, start date,
  status) is created manually or **detected** from a CAS (two or more purchases with the same amount
  on a monthly cadence and an SIP-labelled narration). Instalments come from CAS transactions. F06
  asks F10 (through `obligations.application`, an outbound port with an in-memory fake for tests) to
  maintain an obligation per instalment (due date, amount, linked plan), and F10 reports the status
  back (paid when matched to a bank debit, missed when overdue). F06 shows "instalments made",
  "missed" and next due. Until F10 is built the port is a no-op adapter and SIP "missed" is computed
  by F06 itself from the plan and CAS data with a visible note (O-09).
- **Rationale**: The constitution makes every commitment an obligation, with F10 the owner of the
  lifecycle.
- **Alternatives considered**: F06 owning reminders (duplicates F10).

## R16. Asset allocation and the chart

- **Decision**: Allocation is a read model: Σ owner-share market value per class ÷ Σ valued total,
  with unvalued holdings listed separately and not counted at zero. Percentages are computed from
  decimals, shown to 2 places, with the largest-remainder rule so shown percentages sum to 100.00.
  Target allocation (`TargetAllocation`, effective-dated, sums to 100) yields drift per class in
  percentage points and rupees as information only, with no buy or sell wording (FR-026). F02's FD and
  RD appear through `accounts.application.deposit_valuations(as_of)` read-only, labelled with their
  F02 source (FR-028).
  - **Chart**: the design-system plan requires allocation charts to use the validated palette with at
    most 5 series and a table view. There are 10 classes, so the chart shows the four largest classes
    plus "Other classes" (listed in the table view), and always offers "View as table" (WCAG 1.1.1).
    Each series has a direct label and a pattern or icon, never colour alone. The F06 spec does not
    state the 5-series rule even though `specs/022-design-system/plan.md` expects it there; this plan
    follows the design-system plan and the spec now carries the matching line (FR-025a, O-10).
- **Rationale**: Honest facts view; the unvalued list keeps the percentages truthful.
- **Alternatives considered**: counting unvalued holdings at cost (invents a value); a pie of all ten
  classes (unreadable, breaks the palette limit).

## R17. Performance and caching

- **Decision**: Derived data is computed on read from the replay (R5) and prices (R6), with these
  budgets for a household of about 150 holdings, 15,000 transactions and 10 years of daily prices for
  held instruments:
  - portfolio summary (total cost, total value, XIRR, allocation) in under 3 s (SC-007 gives 10 s);
  - holding detail with lots in under 500 ms;
  - XIRR for a holding of 500 flows in under 100 ms.
  Indexes: (`tenant_id`, `holding_id`, `trade_date`, `sequence`) on transactions; (`instrument_id`,
  `price_date` DESC) on prices; replay fetches one holding's transactions in one query. If the
  summary misses its budget, add an in-process memo keyed by (holding, last transaction id,
  price high-water mark) before any stored copy. A stored copy is a last resort and would be a
  disposable cache table, never a source of truth.
- **Rationale**: Principle I forbids a second copy of a fact; measure first (Constitution: bounded run
  time).
- **Alternatives considered**: materialised daily valuation snapshots (fast, but a second copy, and
  mutation by price corrections).

## R18. Security and privacy

- **Decision**: Folio numbers, demat client ids, PRAN, UAN, PPF account numbers, crypto wallet
  addresses and exchange account ids are field-encrypted with the per-tenant key (AES-256-GCM,
  F02 R4 pattern), shown as `last4` (masked), searchable only through a keyed blind index, and
  revealed only after re-authentication with an audited, rate-limited reveal (FR-031, FR-024's
  crypto clause). Statement passwords are handled by F09 (opt-in, never displayed). The AI reading
  path of F03 is optional and its redaction rules apply to investment statements (identifiers
  redacted). No broker credentials, API tokens, OTPs or trading passwords are accepted anywhere
  (no broker API linking; import is by file only). No endpoint can place an order or a trade
  (FR-029); the API has no such route and a contract test asserts it. Outbound requests are limited
  to the allow-listed price publishers; a test records all outbound requests during a full price
  refresh and asserts none carries a household identifier (SC-008).
- **Rationale**: Principle X, F02 patterns.
- **Alternatives considered**: broker API integration for live holdings (credentials and an order-
  capable token; ruled out by the constitution's "never stored" and "no action").

## R19. Testing strategy (specific to F06)

- **Decision**: Test-first for the money core (replay, FIFO, corporate actions, returns, FX split,
  valuation precedence). Hypothesis properties: replay idempotent and order-stable; splits and
  bonuses conserve total cost; units never negative; Σ allocation percentages = 100.00; price effect
  + currency effect = INR gain; XIRR(flows) satisfies NPV(r) ≈ 0 and agrees with the oracle; adding an
  unvalued holding never changes any total. Golden-file tests per reader (CAS CAMS/KFin, CAS demat,
  EPF, NPS, one household broker reader) on anonymised files under
  `tests/fixtures/anonymised/f06/`. Integration on PostgreSQL (RLS, append-only triggers, FK raw SQL,
  exclusion of duplicate natural keys). Contract tests via schemathesis. Isolation tests for every
  endpoint. Acceptance tests mapping to SC-001..SC-009 on a representative portfolio. 100% line and
  branch coverage. Frontend Vitest and Playwright with axe in light and dark mode.
- **Rationale**: Principle IX.
- **Alternatives considered**: none; all gates are binding.

## R20. Retirement view

- **Decision**: `retirement_summary(as_of, fy)` assembles EPF, PPF and NPS from their holdings: balance
  and as-of date; contributions this FY (EPF employee and employer separate; employer split into the
  EPF share and pension-fund (EPS) share where the passbook gives it); interest earned this FY
  (credited interest only); lock-in or maturity date (PPF 15 years from the FY of opening, with the
  extension option recorded by the owner; NPS vesting at the owner's recorded retirement age or 60;
  EPF no fixed date). A balance older than its latest statement date is labelled with that date;
  accrued-but-unconfirmed interest is never added, but a **projection line** (labelled, with rate and
  assumptions stated) may be shown beside it (US6 scenario 5, FR-024). Tier I and Tier II are separate
  holdings (US6 scenario 3). PPF interest is credited annually on 31 March; the app records the credit
  from the statement, not from a computed rate.
- **Rationale**: Directly mirrors FR-024.
- **Alternatives considered**: computing PPF interest from the published rate (an inference; the
  statement is the fact).
