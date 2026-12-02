# Feature Specification: Investment Portfolio

**Feature Branch**: `009-investment-portfolio` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F06", drawn from `docs/requirements/feature-catalogue.md` (F06
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-009 (Investment Portfolio, adding ETFs, gold and silver, PPF and NPS to scope),
R-042 (EPF/PPF/NPS retirement portfolio), R-043 (physical gold, digital gold, SGB), R-002, R-060
(holders and responsibility), constitution Scope of Records (shareholdings in the owner's company
held as investments). Constitution Principles I and II (primary), III, VI, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: mutual funds and SIPs; stocks and ETFs; gold
and silver; fixed deposits; PPF, EPF and NPS; investment returns; XIRR and CAGR; asset allocation.

**Depends on**: F01 Ledger core, F02 Accounts (fixed and recurring deposits live there), F09 Document
vault, F03 Ingestion (vault/gate/review pattern), F05 Loans (gold pledged under gold loans), F10
Obligations (SIP instalments and missed SIPs). **Feeds**: F07 net worth, F08 goals, F12 health score,
F14 tax planner (capital gains, 80C), F17 reports.

## Overview

The portfolio records every investment the household holds — mutual funds and SIPs, stocks and ETFs,
gold (physical, digital, Sovereign Gold Bonds) and silver, PPF, EPF and NPS, unlisted shares — with
every buy, sell, dividend, interest credit and contribution as a fact from its source statement. Each
holding shows two separate numbers: what it cost (cost basis) and what it is worth (market value),
each with its source and date. Returns (XIRR, CAGR, absolute) are computed only from recorded cash
flows and official published prices; when a price is missing the return is shown as unknown, never
guessed. The owner sees asset allocation across all holdings, and a retirement view of EPF, PPF and
NPS. Fixed deposits from F02 appear in the portfolio and allocation.

## Clarifications

### Session 2026-11-28

- Q: How should the platform learn to read broker, EPF, NPS and other investment statements beyond the
  CAS? → A: The same way as F03: built-in readers for the CAS (mutual funds and demat), EPF passbook
  and NPS statement; for brokers and anything else, the owner's assistant builds a deterministic reader
  through the connector, saved only when units and balances add up exactly; optional AI reading with
  the owner's own key; manual entry always available.
- Q: Should investments outside India be tracked? → A: Yes: foreign stocks and ETFs held in their
  own currency with their exchange's prices; INR values use dated exchange rates, gains split into price
  and currency effects, and holdings marked for foreign-asset reporting in F14.
- Q: Which other investment types should be covered? → A: All of: bonds and debentures, REITs and
  InvITs, crypto, and peer-to-peer lending and similar (invoice discounting, post office schemes such as
  NSC, KVP and SCSS).

## Scope boundaries

- **In scope**: holdings and transactions for mutual funds (including SIPs), stocks and ETFs, physical
  gold and silver, digital gold, SGBs, PPF, EPF, NPS, unlisted shares and other manually valued
  investments; imports of CAS, broker holdings/transaction statements, EPF passbook and NPS statements;
  cost basis (lots, FIFO); market valuation from official prices with source and date; dividends,
  interest, corporate actions; realised and unrealised gains; XIRR, CAGR and absolute returns; asset
  allocation (with an optional target and drift); retirement view; pledged gold; FD/RD display from F02;
  foreign stocks and ETFs held in their own currency; bonds and debentures; REITs and InvITs; crypto;
  peer-to-peer lending, invoice discounting and post office schemes (all clarified 2026-11-28).
- **Out of scope (other features)**: tax computation on gains (F14, which uses the lots and holding
  periods here); goals (F08); placing orders or any trade (never); recommendations of what to buy or
  sell (not provided); real-estate holdings (F15/F22); insurance-linked investment policies (F16); demergers and spin-offs (the owner enters them manually); cost methods other than first-in-first-out.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import mutual fund holdings from a CAS (Priority: P1)

The owner uploads their monthly Consolidated Account Statement (CAS) PDF, which is password-protected.
The system stores it in the vault, reads every folio, scheme and transaction (purchases, SIP
instalments, redemptions, switches, dividends, stamp duty), checks that each folio's units add up, and
posts new transactions. Each scheme shows units, cost, and the value stated on the CAS as of its date.

**Why this priority**: Mutual funds are the owner's main investment type, and the CAS is the one
authoritative source covering all of them; this is the fastest path to a correct portfolio.

**Independent Test**: Import an anonymised CAS covering five folios; confirm units per scheme match the
CAS, the per-folio unit check passes, cost basis equals the sum of purchase amounts less redeemed lots,
and re-importing the next month's CAS adds only new transactions.

**Acceptance Scenarios**:

1. **Given** a password-protected CAS PDF, **When** uploaded, **Then** it is stored unaltered in the
   vault, unlocked with the saved or entered password (F09), and read into folios, schemes and
   transactions.
2. **Given** each folio-scheme, **When** checked, **Then** opening units + units bought − units
   redeemed = closing units, exactly to the units' stated decimals; any failure sends the CAS to the
   review queue and nothing is posted.
3. **Given** a verified CAS, **When** posted, **Then** each purchase is a transfer from the paying bank
   account (not an expense), each SIP instalment is matched to its bank debit, and stamp duty is part of
   the cost.
4. **Given** the next month's CAS overlapping the previous one, **When** imported, **Then** already
   recorded transactions are recognised and only new ones are posted.
5. **Given** a scheme on the CAS with no prior record, **When** imported, **Then** the holding is
   created with its holders as stated on the folio, for the owner to confirm responsibility (F02 rules).
6. **Given** the CAS's stated value and NAV date, **When** shown, **Then** the value is labelled with
   that NAV date and the CAS as its source.

---

### User Story 2 - See cost versus current value for every holding (Priority: P1)

For every holding, the owner sees units or quantity, cost basis, current market value, unrealised gain,
and where and when the value came from (for example "AMFI NAV of 27-Nov-2026" or "NSE closing price of
27-Nov-2026" or "Gold 22K rate of 27-Nov-2026"). Holdings without a usable price show value unknown.

**Why this priority**: The catalogue's core note — cost basis versus market value, each with its
valuation source and date — and the input to net worth (F07).

**Independent Test**: For a portfolio of funds, stocks and gold, update prices and confirm each value
equals units × the published price for that date with source and date shown, and that a holding whose
price is missing shows "value unknown" and is excluded from totals with a note.

**Acceptance Scenarios**:

1. **Given** 1,234.567 units of a fund with NAV ₹45.6789 on 27-Nov-2026, **When** valued, **Then** the
   value is ₹56,393.66 (rounded at the final step), shown with "NAV 27-Nov-2026" as source and date.
2. **Given** a published price more than 5 working days old, **When** shown, **Then** the value is
   flagged as stale with its date.
3. **Given** a holding with no published price available, **When** shown, **Then** its value is
   unknown, it is excluded from market-value totals, and the total states how many holdings are
   unvalued.
4. **Given** any holding, **When** opened, **Then** cost basis is broken down by lot (date, units,
   cost per unit) and the remaining units of each lot after sales are shown.
5. **Given** the portfolio total, **When** shown, **Then** total cost, total market value and total
   unrealised gain are shown, with values and costs never mixed in one figure.
6. **Given** obtaining published prices, **When** done, **Then** it does not reveal to any outside
   party which instruments the household holds.

---

### User Story 3 - Track stocks and ETFs (Priority: P1)

The owner imports their broker's holdings and tradebook (or depository CAS for demat holdings) and the
system records each buy and sell with brokerage, taxes and charges, dividends with tax deducted, and
corporate actions (splits, bonuses, mergers). Holdings, cost and value are shown as for funds.

**Why this priority**: Stocks and ETFs are explicit owner sub-features (R-009).

**Independent Test**: Import a tradebook with buys, a partial sell, a 1:2 split and a dividend;
confirm holdings quantity, FIFO cost of remaining shares, realised gain on the sale, dividend income
net of TDS, and that the split changes quantity but not total cost.

**Acceptance Scenarios**:

1. **Given** a tradebook with two buys of a stock and one partial sale, **When** imported, **Then** the
   remaining quantity and its cost follow first-in-first-out, and the realised gain on the sale (sale
   proceeds less charges minus FIFO cost) is recorded as income.
2. **Given** brokerage, exchange charges, stamp duty and securities transaction tax on a trade, **When**
   recorded, **Then** purchase charges are added to cost and sale charges reduce proceeds, each kept
   visible.
3. **Given** a 1:2 split, **When** recorded, **Then** quantity doubles, cost per share halves and total
   cost is unchanged; lots keep their original dates.
4. **Given** a dividend of ₹1,000.00 with ₹100.00 TDS, **When** recorded, **Then** ₹1,000.00 is
   dividend income, ₹100.00 tax paid in advance and ₹900.00 reaches the bank account.
5. **Given** the broker's holdings statement, **When** compared with the platform's holdings, **Then**
   any quantity difference is flagged and must be resolved; the platform never adjusts quantity silently.

---

### User Story 4 - Know my returns: XIRR, CAGR and absolute (Priority: P1)

The owner sees returns per holding, per asset class and for the whole portfolio, over all time and for
chosen periods (this FY, last 1/3/5 years): XIRR for holdings with multiple cash flows (SIPs), CAGR for
single lump sums, and absolute return. Each return shows the cash flows and values it was computed from.

**Why this priority**: Returns are explicitly requested (R-009); without honest returns the owner
cannot judge any investment.

**Independent Test**: For a SIP with 24 monthly instalments and a lump-sum holding, confirm XIRR and
CAGR match an independent calculation from the same dated cash flows and end value, and that a holding
with unknown value shows return unknown.

**Acceptance Scenarios**:

1. **Given** 24 SIP instalments of ₹5,000.00 and a current value of ₹1,42,300.00, **When** XIRR is
   computed, **Then** it matches an independent XIRR on the same dated cash flows to 0.01 percentage
   points, and the owner can view the list of cash flows used.
2. **Given** a lump sum of ₹1,00,000.00 invested 3 years ago now worth ₹1,40,000.00, **When** CAGR is
   shown, **Then** it is 11.87% with start and end dates and values shown.
3. **Given** a period return for this FY, **When** computed, **Then** the start value is the market
   value at the period start (from a published price on or before that date) and any missing start
   price makes the period return unknown.
4. **Given** a holding whose current value is unknown, **When** returns are shown, **Then** its return
   is unknown and it is excluded from portfolio returns with a note.
5. **Given** dividends paid out, **When** included, **Then** they count as cash flows received in XIRR.
6. **Given** any return, **When** shown, **Then** it is labelled as computed from recorded facts and
   published prices, and never from an estimated or invented price.

---

### User Story 5 - Gold and silver: physical, digital and SGBs (Priority: P2)

The owner records gold jewellery and coins (weight in grams, purity 24K/22K/18K, purchase date, cost
including making charges, invoice in the vault), digital gold (grams, provider), and Sovereign Gold
Bonds (units, issue price, issue date, maturity, half-yearly interest). Physical and digital gold are
valued at the market rate per gram for their purity; SGBs at their market price or the gold rate;
gold pledged under a gold loan (F05) is shown as pledged.

**Why this priority**: R-043; gold is a large household asset, often pledged, but valued differently
from market securities.

**Independent Test**: Record 40 g of 22K jewellery, 5 g of digital gold and 10 SGB units; confirm each
value from the gold rate of a date, SGB interest credits recorded as income, and the pledged 40 g shown
as pledged against the gold loan.

**Acceptance Scenarios**:

1. **Given** 40 g of 22K jewellery bought for ₹2,40,000.00 including ₹18,000.00 making charges, **When**
   valued with the 22K rate of ₹7,150.00/g, **Then** market value is ₹2,86,000.00 (metal value only),
   cost basis ₹2,40,000.00, and the making charges are visible within cost.
2. **Given** that jewellery is pledged under a gold loan in F05, **When** shown, **Then** it is marked
   pledged with the loan linked; it remains an owned asset and is shown as not freely available.
3. **Given** 10 SGB units with 2.5% annual interest paid half-yearly, **When** an interest credit of
   ₹750.00 arrives, **Then** it is matched as interest income on the SGB.
4. **Given** SGB redemption at maturity, **When** recorded, **Then** proceeds are a transfer into the
   bank account and the gain is recorded as realised.
5. **Given** silver coins of 100 g, 999 purity, **When** valued, **Then** the silver rate per gram of
   the date is used, with source and date.
6. **Given** digital gold held with a provider, **When** valued, **Then** the provider's stated value or
   the market gold rate is used, with source and date stated.

---

### User Story 6 - Retirement portfolio: EPF, PPF and NPS (Priority: P2)

The owner imports the EPF passbook (employee and employer contributions, interest), records PPF
deposits and annual interest, and imports NPS statements (contributions, units by scheme, NAV). A
retirement view shows each scheme's balance with its as-of date, contributions this FY, interest
earned, lock-in or maturity dates, and the combined total.

**Why this priority**: R-042; retirement savings are large and long-term but change slowly, so they
follow the market-traded holdings.

**Independent Test**: Import an EPF passbook for one year, record PPF deposits and the 31-March interest
credit, import an NPS statement; confirm each balance equals its source, contributions this FY and the
combined retirement total.

**Acceptance Scenarios**:

1. **Given** an EPF passbook, **When** imported, **Then** monthly employee and employer contributions
   and the annual interest credit are recorded, the balance equals the passbook closing balance, and
   the passbook is stored in the vault.
2. **Given** PPF deposits during the year, **When** the annual interest is credited, **Then** interest is
   recorded as income and the balance equals the PPF statement or passbook.
3. **Given** an NPS statement with units per scheme and NAVs, **When** imported, **Then** each scheme's
   units and value are recorded with the NAV date, and Tier I and Tier II are kept separate.
4. **Given** the retirement view, **When** opened, **Then** EPF, PPF and NPS are shown with balance and
   as-of date, contributions this FY (employee and employer separately for EPF), interest earned this FY,
   lock-in or maturity dates, and the total.
5. **Given** an EPF balance last confirmed 9 months ago, **When** shown, **Then** it is labelled with
   that date; any interest accrued since is not added unless shown as a labelled projection.

---

### User Story 7 - See asset allocation (Priority: P2)

The owner sees how their investments (and deposits) are split across equity, debt, gold, silver,
cash-like deposits and retirement schemes, by market value, overall and per household member's
responsibility share. They may set a target allocation and see the drift from it.

**Why this priority**: Explicit sub-feature (R-009); an overview built on valued holdings.

**Independent Test**: With holdings across classes, confirm allocation percentages equal each class's
market value over total, that unvalued holdings are listed separately, and that drift from a target
is shown as facts only.

**Acceptance Scenarios**:

1. **Given** holdings valued at equity ₹6,00,000, debt ₹2,00,000, gold ₹2,86,000 and FDs ₹1,14,000,
   **When** allocation is shown, **Then** percentages are 50%, 16.67%, 23.83% and 9.5% of ₹12,00,000.
2. **Given** a hybrid mutual fund, **When** classified, **Then** it appears in a "hybrid" class (not
   split by guesswork) unless the owner sets a split for it.
3. **Given** a target allocation of 60/20/15/5, **When** shown, **Then** the difference per class is
   displayed in percentage points and rupees, as information, with no buy or sell recommendation.
4. **Given** unvalued holdings, **When** allocation is shown, **Then** they are listed separately and
   not counted at zero.
5. **Given** holdings with different responsibility shares (F02 rules), **When** viewed in the default
   view, **Then** allocation uses the owner's economic share; a legal-ownership view is available.

---

### User Story 8 - SIPs, unlisted shares and other investments (Priority: P3)

The owner sees each active SIP (scheme, amount, date, bank, start, instalments made, missed
instalments), records shares in their own company or in companies they have invested in, and other
unlisted or manually valued investments with a valuation they enter and its source and date.

**Why this priority**: Rounds out coverage; SIP tracking relies on CAS data from US1.

**Independent Test**: Set up a SIP; confirm instalments from the CAS are linked, a missed month is
flagged through F10, and an unlisted shareholding shows cost and the owner's valuation with its date.

**Acceptance Scenarios**:

1. **Given** a ₹5,000.00 monthly SIP on the 5th, **When** set up or detected from the CAS, **Then** an
   F10 obligation tracks each instalment and a missed instalment is flagged.
2. **Given** shares in the owner's private company, **When** recorded, **Then** cost is held as paid and
   value is the owner's stated valuation with its date and basis, labelled as an owner estimate, or
   cost if no valuation exists, labelled as such.
3. **Given** fixed and recurring deposits from F02, **When** the portfolio is shown, **Then** they
   appear in the portfolio and allocation (read-only from F02).

---

### Edge Cases

- **Switches between schemes**: recorded as a redemption and a purchase with realised gain on the
  redemption; no money passes through a bank account.
- **Scheme mergers or name changes**: holdings move to the new scheme with original lots and dates
  kept.
- **Dividend reinvestment**: recorded as dividend income and a purchase of units on the same date.
- **Units with more decimals than displayed**: stored and calculated at the registrar's precision;
  rounding only on display and final money values.
- **Joint folios and minors' folios**: holders as stated on the folio, responsibility per F02 rules.
- **CAS showing a folio with zero units**: the holding stays in history as closed.
- **Stock delisted or suspended**: last published price shown as stale with date; the owner may mark it
  value unknown.
- **Bonus or rights issues**: bonus at zero cost with the bonus date; rights as a new purchase.
- **Gold bought without invoice** (inherited jewellery): cost unknown, value from weight and purity;
  gains shown as unknown.
- **Purity unknown**: value unknown until the owner records purity; never assumed.
- **Price for a holiday or weekend**: the latest published price on or before the date is used and its
  date shown.
- **NPS and EPF statements lagging** by months: balances show their as-of date; no filling with
  estimates.
- **Investments in someone else's name** (a parent's PPF the owner funds): tracked under F02 holder and
  responsibility rules.

## Requirements *(mandatory)*

### Functional Requirements

**Holdings and transactions**

- **FR-001**: System MUST record holdings of: mutual fund schemes (by folio), stocks, ETFs, Sovereign
  Gold Bonds, physical gold and silver items, digital gold and silver, PPF, EPF, NPS (Tier I and II by
  scheme), unlisted shares, foreign stocks and ETFs, bonds and debentures (government, corporate, NCDs,
  tax-free), REITs and InvITs, crypto, peer-to-peer lending and invoice discounting, post office schemes
  (NSC, KVP, SCSS and similar), and other manually valued investments, each with holders and
  responsibility (F02 rules) and backed by ledger asset accounts.
- **FR-002**: System MUST record investment transactions: purchase, SIP instalment, redemption/sale,
  switch, dividend paid out, dividend reinvested, interest credit, contribution (employee/employer),
  bonus, split, merger, rights, charges and taxes (brokerage, STT, stamp duty, exchange charges, TDS);
  and, for the added types: bond coupon and maturity or call; REIT/InvIT distributions split into
  interest, dividend and repayment of capital (repayment of capital reduces cost, not income);
  transfers of crypto between the household's own exchange accounts and wallets (not a sale); and
  peer-to-peer repayments split into principal and interest, with defaults and write-offs.
- **FR-003**: Purchases and contributions MUST be recorded as transfers from the paying account (not
  expenses); redemptions and maturities as transfers back with realised gain or loss recorded
  separately; dividends and interest as income with TDS recorded as tax paid in advance.
- **FR-004**: Unit and quantity figures MUST be stored and calculated at the source's precision
  (for example 3 or 4 decimal places for fund units), never rounded before final money values.

**Imports**

- **FR-005**: System MUST import CAS statements (mutual funds and demat holdings), broker tradebooks and
  holdings statements, EPF passbooks and NPS statements through the F03 pattern: original in the vault,
  a gate, review on failure, de-duplication of overlapping statements.
- **FR-005a**: Investment statement readers MUST follow F03's reader rules (F03 FR-009a–g): built-in
  readers for the CAS (mutual funds and demat holdings), EPF passbook and NPS statement; household
  readers for brokers and other formats created and fixed by the owner's assistant through the
  connector, deterministic, versioned and saved only when every sample passes the FR-006 gate; and
  optional AI reading with the owner's own key, whose results must pass the gate and owner review.
- **FR-006**: The import gate MUST check, per holding, opening units + units added − units removed =
  closing units; for EPF and PPF, opening balance + contributions + interest − withdrawals = closing
  balance.
- **FR-007**: System MUST flag any difference between a statement's stated holdings and the platform's
  holdings, and MUST NOT adjust quantities silently.
- **FR-008**: Manual entry MUST be available for every holding and transaction type.

**Cost basis**

- **FR-009**: System MUST keep lots (date, units, cost including purchase charges) and allocate
  redemptions and sales to lots first-in-first-out, showing remaining lots and their holding periods.
- **FR-010**: Corporate actions (split, bonus, merger) MUST adjust units and cost per unit without
  changing total cost or lot dates (bonus lots at zero cost dated at allotment).
- **FR-011**: Realised gain or loss MUST be recorded on each sale or redemption as proceeds net of
  charges minus FIFO cost, and made available to F14 with lot dates.

**Valuation**

- **FR-012**: Every holding MUST show cost basis and market value as separate figures, each with its
  source and date; they MUST never be combined into a single figure.
- **FR-013**: Market value MUST be computed only as units × an officially published price (mutual fund
  NAV, exchange closing price, published gold/silver rate per gram for the purity, NPS NAV), or taken
  from a statement's stated value, or an owner-entered valuation labelled as an owner estimate.
- **FR-013a**: Foreign holdings MUST be held, priced and costed in their own currency, using the
  published closing price on their exchange; INR values for cost and market value MUST use dated
  exchange rates (F02 FR-005a): cost at the rate on each purchase date, market value at the rate on the
  valuation date. Gains MUST be shown split into the price effect and the currency effect, and an
  unknown price or rate MUST make the INR value unknown.
- **FR-013b**: Foreign holdings MUST be marked for foreign-asset reporting and made available to F14 with
  the values and dates its rules require; returns (FR-019) MUST be computable in INR and in the holding's
  own currency.
- **FR-013c**: Valuation for the added types MUST follow FR-013: bonds and debentures at the exchange
  closing price when traded, otherwise at face value plus accrued interest labelled Derived; REITs and
  InvITs at the exchange closing price; crypto at a published price from a recognised exchange with its
  source and time, held in units at full precision; peer-to-peer lending at outstanding principal from
  the platform's statement, less defaults; post office schemes at principal plus contractually accrued
  interest, labelled Derived. Crypto wallet addresses and exchange account identifiers MUST be stored
  protected and shown masked.
- **FR-014**: The price used MUST be the latest published price on or before the valuation date; prices
  older than 5 working days MUST be flagged stale.
- **FR-015**: A holding without a usable price MUST show market value unknown and be excluded from
  value totals, with the count of unvalued holdings stated.
- **FR-016**: Physical gold and silver MUST be valued on metal content only (weight × purity rate);
  making charges remain in cost.
- **FR-017**: Obtaining published prices MUST NOT reveal to any outside party which instruments the
  household holds.
- **FR-018**: System MUST be able to value the portfolio as of any past date using prices published on
  or before that date, so historical values are reproducible.

**Returns**

- **FR-019**: System MUST compute XIRR from dated cash flows (purchases, contributions, dividends paid
  out, redemptions) and the ending value, per holding, asset class and portfolio, for all time and any
  chosen period.
- **FR-020**: System MUST compute CAGR for single-investment holdings and absolute return for all
  holdings, showing start and end values and dates.
- **FR-021**: Each return MUST show the cash flows and values it used; a return MUST be unknown when its
  start or end value is unknown, and MUST NEVER use an estimated or invented price.

**Gold, silver, SGBs, pledges**

- **FR-022**: Physical gold and silver items MUST record description, weight, purity, purchase date,
  cost (with making charges), invoice link, holders and location note; digital holdings MUST record
  grams and provider; SGBs MUST record units, issue price and date, interest rate and maturity.
- **FR-023**: Gold pledged under an F05 gold loan MUST be marked pledged with the loan linked, remain an
  owned asset, and be shown as not freely available.

**Retirement view**

- **FR-024**: System MUST show EPF, PPF and NPS balances with as-of dates, contributions this FY
  (employee and employer for EPF), interest earned this FY, lock-in and maturity dates, and the
  combined retirement total; balances MUST NOT include unconfirmed interest except as a labelled
  projection.

**Allocation**

- **FR-025**: System MUST show allocation by asset class (equity, debt, hybrid, gold, silver,
  deposits, retirement schemes, REITs and InvITs, crypto, other) by market value, overall and by responsibility share (default)
  or legal ownership; unvalued holdings MUST be listed separately.
- **FR-025a**: Allocation charts MUST use the validated chart palette (at most 5 series) and offer a "view as table" alternative; colour MUST never be the only cue (design-system rules; plan R16).
- **FR-026**: The owner MAY set a target allocation; System MUST show drift per class in percentage
  points and rupees as information only, with no buy or sell recommendation.

**SIPs**

- **FR-027**: System MUST track SIPs (scheme, amount, day, bank, start, instalments made) and create F10
  obligations for instalments so missed instalments are flagged.

**Deposits**

- **FR-028**: Fixed and recurring deposits from F02 MUST appear in portfolio totals and allocation,
  read-only.

**General**

- **FR-029**: System MUST NOT place any order or initiate any trade or transfer.
- **FR-030**: Every import, manual transaction, valuation override, corporate action and target change
  MUST write an audit record.
- **FR-031**: Folio, demat, PRAN and UAN identifiers MUST be stored protected and shown masked.
- **FR-032**: Investment data MUST be visible only to the owning household and isolated from every other
  household.

### Key Entities *(include if feature involves data)*

- **Instrument**: shared reference data for a fund scheme, stock, ETF, SGB series or NPS scheme
  (identifier, name, type, asset class).
- **Holding**: the household's position in an instrument or item (folio or demat account, units or
  weight, holders and responsibility, state), backed by a ledger account.
- **Investment transaction**: a dated event on a holding (FR-002), with units, price, amount, charges,
  source and status.
- **Lot**: a purchase lot with date, units, cost, and remaining units.
- **Published price**: a shared, dated price for an instrument or metal purity, with its source.
- **Valuation**: a holding's value as of a date with source (published price, statement, owner
  estimate) and status (Verified, Derived, Unknown, stale).
- **Physical metal item**: description, weight, purity, making charges, invoice link, pledge link.
- **Retirement account**: EPF (UAN, establishments), PPF (account, maturity), NPS (PRAN, tiers,
  schemes).
- **SIP**: scheme, amount, day, bank, start and status, linked to F10 obligations.
- **Target allocation**: owner-set percentages per asset class.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For anonymised reference CAS, tradebook, EPF passbook and NPS statements, 100% of holdings
  and transactions match the source exactly, and imported closing units/balances equal the statement.
- **SC-002**: XIRR and CAGR match an independent calculation on the same cash flows to within 0.01
  percentage points in 100% of test cases.
- **SC-003**: 0 returns or values are shown that rely on a price not published by an official source,
  a statement, or an owner valuation labelled as such (verified across the test portfolio).
- **SC-004**: Investment purchases and contributions contribute ₹0.00 to spending in 100% of test cases.
- **SC-005**: Monthly CAS import and posting takes the owner under 3 minutes when the gate passes.
- **SC-006**: The portfolio's value on any past date is reproduced identically on repeated computation
  in 100% of checks.
- **SC-007**: The owner can see total cost, total value, overall XIRR and allocation in under 10
  seconds from opening the portfolio.
- **SC-007a**: For seeded foreign holdings, INR cost, INR value and the price/currency split of gains
  match hand computation from the stated prices and rates in 100% of cases.
- **SC-008**: Price retrieval discloses no household holdings to outside parties (verified by
  inspecting all outbound requests in testing).
- **SC-009**: Cross-household access attempts to investment data are refused in 100% of automated
  isolation tests.

## Assumptions

- **Official price sources**: mutual fund NAVs as published daily by the industry body; stock and ETF
  closing prices as published by the exchanges; gold and silver rates per gram as published by a
  recognised bullion association; NPS NAVs as published by pension fund managers. Specific sources
  are named in the plan; any not yet verified are listed there as open questions (O-02, O-03, O-04,
  O-14), each with a labelled owner-entered fallback.
- **FIFO** is used for lots because it matches Indian capital-gains rules for these instruments; F14
  applies tax rules on top.
- **Jewellery valued at metal content**: resale deductions are not assumed; the owner can record an
  owner valuation instead.
- **Asset classes for funds** follow the scheme's official category; hybrid funds stay "hybrid" unless
  the owner sets a split.
- **Investment readers (clarified 2026-11-28)**: built-in readers for CAS, EPF and NPS; broker and other
  formats via assistant-built readers as in F03; spreadsheet mapping and manual entry remain.
- **Unlisted shares**: valued at cost or an owner valuation labelled as an estimate; no automated
  valuation.
- **Gains in reports**: realised gains post to a separate "Investment gains" income group, shown
  separately and not counted in the savings rate unless a report is set to include them (decided 2026-12-02).
- **Foreign gains split**: the price effect is measured at the purchase-date rate and the currency effect on the
  ending value; exchange rates come from F02 (ECB), and currencies outside that set take an owner-entered,
  labelled rate (decided 2026-12-02).
- **Untracked funding**: a purchase or event whose cash came from an account the household does not track, or
  that predates the ledger start, is recorded as "funded from an untracked source" and shown as a gap
  (decided 2026-12-02).
- **No advice**: the platform shows facts, returns and drift; it does not recommend investments.
