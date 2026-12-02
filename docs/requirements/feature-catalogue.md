# Feature Catalogue

The owner's feature requirements of 2026-11-28 are grouped into the feature specs that
`/speckit-specify` will create. Each spec must pass the Constitution Check (Principles I–V).

Sub-features are the owner's words. **Notes for the spec** are additions the spec must
resolve, drawn from Phase A evidence.

**Suggested build order** (by dependency): F01 → F02 → F03 → F04 → F05 → F06 → F07 → F08.

---

## F01 Ledger core (Personal Accounting): R-007

**Owner's sub-features:**
- Double-entry bookkeeping
- Income and expense categorization
- Split transactions
- Recurring transactions
- Transfers and adjustments
- Journal entries
- Transaction attachments and notes

**Notes for the spec:**
- Every other feature posts through this core.
- Adjustments are reversing entries, never edits (Principle II).
- Recurring transactions create expected entries that are confirmed against actual ones, never
  auto-posted as fact.

**Principles:** I, II, IV

## F02 Accounts & reconciliation (Account Management): R-006

**Owner's sub-features:**
- Multiple bank accounts
- Savings and current accounts
- Credit cards
- Cash wallets
- Fixed deposits and recurring deposits
- Account reconciliation
- Inter-account transfers

**Notes for the spec:**
- Card EMI plans live under a card.
- Reconciliation means a statement balance equals the ledger balance as of the statement date.
- Inter-account transfers are matched on both sides.
- A coverage map shows months with missing statements.

**Principles:** I, II

## F03 Statement & email ingestion: R-003

**Owner's sub-features:**
- Email ingestion
- PDF ingestion
- Statement ingestion
- Excel and spreadsheet ingestion

**Notes for the spec:**
- Verification gate before posting.
- De-duplication.
- Password-protected files.
- A parser per institution: the 8 formats from Phase A to start.

**Principles:** II, III

## F04 Categorisation & budgets: R-004, R-010 (budget part)

**Owner's sub-features:**
- Monthly and annual budgets
- Category-wise limits
- Help categorise

**Notes for the spec:**
- A triage queue for uncategorised items.
- Rules learned from corrections.
- Budget-vs-actual computed from the categorised ledger.

**Principles:** IV, V

## F05 Loan management: R-008

**Owner's sub-features:**
- Home loans
- Personal loans
- Gold loans
- Vehicle loans
- EMI schedules
- Interest and principal breakdown
- Part-payment and foreclosure calculator
- Outstanding principal tracking

**Notes for the spec:**
- Also cover credit lines, card EMIs and private loans (Scope of Records).
- Floating-rate history.
- Refinancing links (for example InCred to InCred).
- Outstanding must reconcile to the lender's statement of account.
- Calculators are labelled projections.

**Principles:** I, II

## F06 Investment portfolio: R-009

**Owner's sub-features:**
- Mutual funds and SIPs
- Stocks and ETFs
- Gold and silver
- Fixed deposits
- PPF, EPF and NPS
- Investment returns
- XIRR and CAGR
- Asset allocation

**Notes for the spec:**
- Cost basis versus market value, each with its valuation source and date.
- Imports: CAS, broker statements, EPF passbook.
- Returns are never computed from invented NAVs.

**Principles:** I, II

## F07 Net worth dashboard: R-005

**Owner's sub-features:**
- Total assets vs liabilities
- Current net worth
- Monthly cash flow
- Income vs expenses
- Savings rate
- Net worth history and trends

**Notes for the spec:**
- Every tile drills down to its transactions.
- Historical snapshots are reproducible for any past date.
- Unknown items are listed rather than treated as zero.
- Facts are visually distinct from projections.

**Principles:** I, II, V

## F08 Financial goals: R-010 (goals part)

**Owner's sub-features:**
- Wedding savings
- Emergency fund
- Vacation and home goals
- Goal completion tracking
- Future savings projections

**Notes for the spec:**
- Goals link to real accounts or earmarks.
- Projections state their assumptions.
- The emergency-fund target is based on essential spending plus EMIs (Phase A method).

**Principles:** IV

---

## Second batch (2026-11-28): R-011 to R-022

## F09 Document vault: R-022

**Status:** implemented in `specs/003-document-vault` (backend complete; the OCR accuracy gate still needs a measured run in the worker image).

**Owner's requirement:** "Store invoices, loan agreements, policies and receipts"

**Notes for the spec:**
- Foundational: F03 ingestion stores originals here, so it is built alongside F03.
- Encrypted, identified by content hash, originals immutable.
- A document can link to any record (account, loan, policy, asset, transaction).
- OCR text is stored for search.

**Principles:** II, III

## F10 Bills, obligations, reminders & subscriptions: R-014, R-015, R-062 (expanded: every obligation, per property where relevant)

**Notification channels (R-063):**
- Channels: in-app, email, web push, Telegram, WhatsApp, SMS.
- Each channel and each alert type can be turned on or off by the user.
- Third-party channels start off, need verification before use, and send minimal content.
- WhatsApp and SMS need a business provider account (cost and setup to be decided in the plan).

**Owner's requirements:**
- Subscription Manager: "Track recurring subscriptions and renewals"
- Bill Reminders: "Remind users about EMIs, credit cards, utilities and insurance"

**Notes for the spec:**
- Status lifecycle: received → due → paid, partial or overdue. A bill counts as paid only when
  it is matched to a transaction.
- Subscriptions are detected from recurring payees (Phase A found YouTube, Google Play, Apple,
  Jio and others).
- Reminder channels and timing (for example T-7, T-2 and T-0) are set in the spec.

**Principles:** I, V

## F11 Cash flow forecasting: R-012

**Owner's requirement:** "Predict upcoming 30, 60 and 90-day cash flow"

**Notes for the spec:**
- Built from known obligations (F05, F10), recurring income and average variable spend.
- Labelled as a projection, with a back-test accuracy measure.
- Flags dates when an account would go negative. Phase A found an EMI bounce on 03-Oct-2026.

**Principles:** VI

## F12 Financial health score: R-011

**Owner's requirement:** "Score financial stability based on savings, debt, liquidity and investments"

**Notes for the spec:**
- Transparent components (savings rate, debt-service ratio, months of liquidity, investment
  share), with weights that can be edited and a trend over time.
- Unknown inputs are shown as unknown, not scored as zero.

**Principles:** VI

## F13 EMI optimizer: R-013

**Owner's requirement:** "Recommend which loan to prepay first"

**Notes for the spec:**
- Compares avalanche (highest rate first) with other strategies, with constraints: emergency
  reserve kept, prepayment and foreclosure charges, tax (home-loan interest under s.24(b) and
  principal under s.80C, old regime), and opportunity cost.
- Shows the interest saved and the new payoff dates.
- Depends on F05, F11 and F14.

**Principles:** VI

## F14 Tax planner: R-016

**Owner's requirement:** "Estimate income tax, deductions and tax liability"

**Notes for the spec:**
- Old and new regime compared for the current assessment year.
- Inputs: salary (Form 16, AIS), interest, capital gains, 80C, 80D, home-loan interest and rent.
- TDS and advance-tax tracking.
- An estimate only, and the CA's view governs.
- Tax rules must be versioned by assessment year.

**Principles:** II, VI

## F15 Asset register & warranty manager: R-017, R-018

**Owner's requirements:**
- Asset Register: "Track appliances, electronics, vehicles and property"
- Warranty Manager: "Track purchase dates, warranty expiry and AMC coverage"

**Notes for the spec:**
- Suggests assets from large purchases (Phase A found Cellcronic, Acer, Samsung and others).
- Warranty and AMC expiry reminders through F10.
- Property here is the asset record; full property and tenant management stays a separate,
  later feature.

**Principles:** I, II

## F16 Insurance manager: R-019

**Owner's requirement:** "Track policies, premiums, coverage and renewals"

**Notes for the spec:**
- Premiums matched to transactions.
- A lapse alert when an expected premium does not appear.
- Nominees, cover, exclusions and waiting periods.
- A coverage-gap view (facts only, not advice).

**Principles:** I, VI

## F17 Financial reports: R-020

**Owner's requirement:** "Generate monthly, quarterly and annual financial statements"

**Notes for the spec:**
- Profit and loss, balance sheet, cash flow and trial balance, by calendar month, quarter and
  Indian FY.
- Export to XLSX and PDF.
- Reproducible for locked periods.
- ~~The Phase A workbook is the reference output.~~ Dropped 2026-11-28 (F17 clarification): reports are proven by internal checks and worked test households.

**Principles:** I, II

## F18 AI financial assistant: R-021

**Owner's requirement:** "Ask questions about spending, savings and investments"

**Notes for the spec:**
- Read-only queries over the ledger and reports.
- Every answer cites its source rows.
- Says "not in the data" instead of guessing.
- Off by default for external models; redaction; a local-model option.
- Built last, because it depends on all the others.

**Principles:** VI

---

## Third batch (2026-11-28): R-023 to R-045

### New features

**F19 Credit card management (R-038, R-031)**
- **Owner's requirement:** billing cycles, due dates, utilisation.
- **Notes for the spec:**
  - Statement model: opening balance, spends, EMIs, interest, fees, repayments, New EMI
    conversion, points, total due and minimum due.
  - EMI plans with remaining principal.
  - Utilisation per card and across all cards.
  - Cost per card (Phase A found ₹1.04L of card charges in FY2025-26).
  - Card bills feed F10 and F11.
  - Split out of F02 because the card lifecycle is substantial.
- **Principles:** I, II

**F20 Credit score tracking (R-039)**
- **Owner's requirement:** CIBIL credit score history and reports.
- **Notes for the spec:**
  - Import bureau report PDFs (CIBIL, Experian and others) into F09.
  - Score history chart.
  - Cross-check the accounts listed on the report against the platform's accounts. This catches
    unknown loans, such as the open Union Bank question.
  - Never use bureau login credentials and never scrape; upload only, or an official API if one
    is authorised.
- **Principles:** I, II, III

**F21 GST support (R-041). DEFERRED 2026-11-28 (R-067): not in current scope; to be discussed later**
- **Owner's requirement:** "Useful for business owners and freelancers".
- **Notes for the spec:**
  - Scope must be confirmed first.
  - Company books are kept in Companies Bookkeeping software, so this platform MUST NOT become a second set
    of company books.
  - Proposed scope: personal GST visibility only. That means GST paid on personal and card
    expenses (Phase A found GST on card fees and EMIs), GST on reimbursable expenses claimed from
    the company, and optional freelancer invoicing with GST if personal freelance income exists.
- **Principles:** I, II

**F22 Property management (full) (R-030, R-061, R-062)** (expanded 2026-11-28: full management, not rental-only)
- **Scope added by R-061 and R-062:** maintenance tickets with photos and invoices, staff (maids,
  caretakers, guards), vendors and contractors, utilities, property tax, society and maintenance
  bills, and P&L, NOI and yield per property. Ownership and responsibility shares follow R-060.
- **The earlier rental-only notes below still apply:**
- **Notes for the spec:**
  - Property list.
  - Tenancies and rent schedule, with bank or cash collection.
  - Arrears.
  - Expected rent feeds F11.
  - Full property operations (maintenance, staff, vendors) stay as a later feature.
- **Principles:** I, II

### Amendments to existing features

| Feature | Added by this batch |
|---|---|
| F02 Accounts | Recognise transfers between own accounts automatically, both sides linked (R-028). Card lifecycle moved to F19. |
| F03 Ingestion | CSV, Excel and PDF bank-statement import (R-029). Parsers: HDFC, SBI, ICICI, IDFC FIRST, Union Bank, slice, OneCard, SBI Card and more (R-045). Duplicate-transaction detection (R-025). UPI narration parsing into payee, VPA and reference (R-037). |
| F04 Categorisation | Automatic categorisation (R-024). Recurring-payment detection (R-026). Unusual-spending detection: new payee with a large amount, a category above its usual band, duplicate charges, fee spikes (R-027). UPI spend views (R-037). |
| F05 Loans | Future outstanding by date (R-034). Floating-rate history; EMI and foreclosure calculation (R-044). |
| F06 Investments | Retirement portfolio view of EPF, PPF and NPS (R-042). Physical gold (weight and purity, valued at the market rate), digital gold and SGBs (with SGB interest), and gold pledged under gold loans (R-043). |
| F07 Dashboard | Answers the five questions in Principle I (R-023). |
| F08 Goals | Projected emergency-fund completion date (R-033). |
| F11 Forecast | Horizon extended to 30/60/90 days **and 6 months** (R-023). Predicts salary and rental income (R-030), EMIs and card bills (R-031), monthly disposable income (R-032) and year-end savings (R-035). |
| F14 Tax planner | Old vs new regime comparison (R-040), already noted. |
| F15 Assets | Current estimated market value with its source and date; insurance coverage link to F16; invoice and supporting documents in F09 (R-036). |

---

## Updated build order

1. **Foundation:** F01 Ledger core → F02 Accounts → F09 Document vault → F03 Ingestion
2. **Control:** F04 Categorisation → F19 Credit cards → F05 Loans → F10 Bills & subscriptions → F06 Investments
3. **Insight:** F07 Net worth dashboard → F17 Reports → F11 Forecast → F12 Health score
4. **Planning:** F08 Goals → F13 EMI optimizer → F14 Tax planner
5. **Records & property:** F15 Assets & warranties → F16 Insurance → F22 Property management (full) → F20 Credit score
   - *Deferred:* F21 GST (R-067)
6. **Assistant:** F18 AI financial assistant

**Not yet requested (in the Phase B plan):** settings and audit-log UI. (Notification channels were resolved in R-063.)
