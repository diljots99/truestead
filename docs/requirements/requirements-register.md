# Requirements Register

This register records the owner's requirements word for word, so each one can be traced into the
constitution (`.specify/memory/constitution.md`) and later feature specs.

Status values:
- **Captured:** recorded, not yet confirmed.
- **Confirmed:** confirmed by the owner.
- **Specified:** covered by a feature spec.

| ID | Date | Owner statement (verbatim) | Type | Where it lives | Status |
|---|---|---|---|---|---|
| R-001 | 2026-11-28 | "This platform will be the central control for all the financial decision so this need to work and easy to work with." | Non-functional: reliability, usability | Constitution Principles I and V | Captured |
| R-002 | 2026-11-28 | "This System needs to Record all the Accounts ( Saving Account, Loan accounts Credit Card, Loans of all types, Investments , Mutual Funds and Fixed Deposits . Act as the Store for all the Facts and accurate representation of the Facts" | Non-functional: integrity and completeness; functional scope | Constitution Principles I and II; Scope of Records | Captured |
| R-003 | 2026-11-28 | "This Should Have the ability to Ingest from email, PDF, Statements excels etc" | Functional, with non-functional constraints (verification, privacy) | Constitution Principle III; feature spec "Statement & email ingestion" (pending) | Captured |
| R-004 | 2026-11-28 | "also help plan for budget categorise" | Functional | Constitution Principle IV; feature spec "Categorisation & budgeting" (pending) | Captured |

### Feature requirements (2026-11-28): "it should include these … features for finance tracker as well"

The full sub-feature lists are recorded verbatim in `feature-catalogue.md`.

| ID | Feature area | Type | Where it lives | Status |
|---|---|---|---|---|
| R-005 | Net Worth Dashboard | Functional | F07 | Captured |
| R-006 | Account Management | Functional | F02 | Captured |
| R-007 | Personal Accounting | Functional | F01 | Captured |
| R-008 | Loan Management | Functional | F05 | Captured |
| R-009 | Investment Portfolio (adds ETFs, gold and silver, PPF and NPS to scope) | Functional; scope | F06; constitution Scope of Records | Captured |
| R-010 | Budget & Financial Goals | Functional | F04 (budgets), F08 (goals); constitution Principle IV | Captured |

### Feature requirements, second batch (2026-11-28; pasted feature table)

| ID | Feature | Owner's description (verbatim) | Where it lives | Status |
|---|---|---|---|---|
| R-011 | Financial Health Score | "Score financial stability based on savings, debt, liquidity and investments" | F12; Principle VI | Captured |
| R-012 | Cash Flow Forecasting | "Predict upcoming 30, 60 and 90-day cash flow" | F11; Principle VI | Captured |
| R-013 | EMI Optimizer | "Recommend which loan to prepay first" | F13; Principle VI | Captured |
| R-014 | Subscription Manager | "Track recurring subscriptions and renewals" | F10 | Captured |
| R-015 | Bill Reminders | "Remind users about EMIs, credit cards, utilities and insurance" | F10 | Captured |
| R-016 | Tax Planner | "Estimate income tax, deductions and tax liability" | F14; Principle VI | Captured |
| R-017 | Asset Register | "Track appliances, electronics, vehicles and property" | F15 | Captured |
| R-018 | Warranty Manager | "Track purchase dates, warranty expiry and AMC coverage" | F15 | Captured |
| R-019 | Insurance Manager | "Track policies, premiums, coverage and renewals" | F16 | Captured |
| R-020 | Financial Reports | "Generate monthly, quarterly and annual financial statements" | F17 | Captured |
| R-021 | AI Financial Assistant | "Ask questions about spending, savings and investments" | F18; Principle VI | Captured |
| R-022 | Document Vault | "Store invoices, loan agreements, policies and receipts" | F09; Principle III | Implemented (F09, OCR gate pending) |

### Third batch (2026-11-28): north-star questions, automation, predictions, register, India-specific

| ID | Owner requirement (verbatim, abridged) | Where it lives | Status |
|---|---|---|---|
| R-023 | "the complete financial picture in one place: What do I own? What do I owe? How much money is available? How much am I saving? What is my financial position six months from now?" | Constitution Principle I; F07, F11 | Captured |
| R-024 | "Automatically categorize transactions." | F04 | Captured |
| R-025 | "Detect duplicate transactions." | F03 | Captured |
| R-026 | "Identify recurring payments." | F04, F10 | Captured |
| R-027 | "Detect unusual spending." | F04 (anomaly detection) | Captured |
| R-028 | "Recognize transfers between your own accounts." | F02 | Captured |
| R-029 | "Import bank statements using CSV, Excel and PDF." | F03 | Captured |
| R-030 | Predict "Expected salary and rental income." | F11; rental side needs F22 | Captured |
| R-031 | Predict "Upcoming EMIs and credit card bills." | F11, F10, F19 | Captured |
| R-032 | Predict "Monthly disposable income." | F11 | Captured |
| R-033 | Predict "Emergency fund completion date." | F08 | Captured |
| R-034 | Predict "Future loan outstanding." | F05 | Captured |
| R-035 | Predict "Expected savings at year-end." | F11 | Captured |
| R-036 | Register: "Property, vehicles, electronics and appliances … Purchase date and purchase value … Current estimated market value … Warranty and AMC expiry … Insurance coverage … Invoice and supporting documents." | F15 (links F16, F09) | Captured |
| R-037 | "UPI tracking: Track UPI transactions and payments" | F03 (UPI narration parsing), F04 | Captured |
| R-038 | "Credit card management: Billing cycles, due dates, utilization" | F19 | Captured |
| R-039 | "CIBIL tracking: Credit score history and reports" | F20; Scope of Records | Captured |
| R-040 | "Income tax planner: Old vs New tax regime" | F14 | Captured |
| R-041 | "GST support: Useful for business owners and freelancers" | F21 (scope to confirm) | Captured |
| R-042 | "EPF/PPF/NPS: Retirement portfolio" | F06 | Captured |
| R-043 | "Gold tracking: Physical gold, digital gold, SGB" | F06; Scope of Records | Captured |
| R-044 | "Loan tracking: Floating rates, EMI and foreclosure" | F05 | Captured |
| R-045 | "Bank statement imports: HDFC, SBI, ICICI, IDFC, etc." | F03 (parser list) | Captured |

### Engineering principles (2026-11-28): "Establish the constitution" → constitution v1.0.0

| ID | Owner principle (verbatim) | Where it lives | Status |
|---|---|---|---|
| R-046 | "Use a modular monolithic architecture initially." | Principle VII; Technology Stack | Confirmed |
| R-047 | "Backend: Python Django + Django REST Framework." | Technology Stack | Confirmed |
| R-048 | "Frontend: NextJS+ TypeScript." (replaces React + Vite from the Phase B plan) | Technology Stack | Confirmed |
| R-049 | "Database: PostgreSQL." | Technology Stack | Confirmed |
| R-050 | "All financial transactions must follow double-entry accounting principles." | Principle II; Money & Ledger Rules | Confirmed |
| R-051 | "Use Decimal for all monetary calculations." | Principle II; Money & Ledger Rules | Confirmed |
| R-052 | "Never use floating-point arithmetic for money." | Principle II; Money & Ledger Rules (CI-enforced) | Confirmed |
| R-053 | "Every financial transaction must balance." | Principle II; DB-enforced invariants | Confirmed |
| R-054 | "Maintain audit logs for financial changes." | Principles II and X | Confirmed |
| R-055 | "Follow SOLID, DRY, KISS and clean architecture principles." | Principle VII | Confirmed |
| R-056 | "Implement comprehensive automated tests." | Principle IX | Confirmed |
| R-057 | "API-first development." | Principle VIII | Confirmed |
| R-058 | "Security and data privacy are mandatory." | Principle X | Confirmed |
| R-059 | "Design the architecture to support future SaaS multi-tenancy." | Principle XI | Confirmed |

## Open decisions (do not block the constitution)

| ID | Question | Affects |
|---|---|---|
| Q-01 | ~~Confirm the proposed targets~~ **Resolved 2026-11-28 → R-064, R-065** | Constitution 1.4.0, Principles V and IX |
| Q-02 | ~~GST scope~~ **Resolved 2026-11-28 → R-066, R-067: GST deferred, to discuss later** | F21, Constitution 1.5.0 |
| Q-03 | ~~Rental income only, or full property operations?~~ **Resolved 2026-11-28 → R-061** | F22, Constitution 1.2.0 |
| Q-04 | ~~Include joint and family-member accounts?~~ **Resolved 2026-11-28 → R-060** | Constitution 1.1.0 |
| Q-05 | ~~Notification channels~~ **Resolved 2026-11-28 → R-063** | F10, Constitution 1.3.0 |
| Q-06 | ~~Mailboxes beyond Gmail~~ **Resolved 2026-11-28 (F03 clarification): any mailbox with secure read-only access** | F03 |

## Clarifications

### Session 2026-11-28

- Q: Should the platform track only the owner's accounts and assets, or also shared or family-owned ones? → A: "The platform should not Limit. A user can add things that they do not own as well to track and also can then take repsonsisblity of them as well. like a gold loan is on my mothers name but its my responsibility to pay of the gold loan" (R-060)
- Q: For properties, rental income only or full property management? → A: "B, full property management now … Also it should also track property tax, bills( utilities, Maintaince, Society Bills ), and other obligations everything" (R-061, R-062)
- Q: Which channels should send reminders and alerts? → A: "We can keep all the channels of Notification like in app notification, web push, telegram, whatsapp SMS but user can enable and disable them" (R-063)
- Q: Should the proposed speed and quality targets become binding? → A: "a month's statements closed in under 30 minutes; under 3 seconds per categorisation decision; test coverage of 100% this is non negotiatble" (R-064, R-065)
- Q: What should GST support cover in the personal platform? → A: "Personal Finance and Company Finance should be seprate but we can skip GST module for now but will build it later not now and talk about it later" (R-066, R-067)

| ID | Requirement | Where it lives | Status |
|---|---|---|---|
| R-060 | Track any item regardless of legal ownership. Record the legal holder(s) and economic responsibility separately. Net worth defaults to the economic-responsibility view, with a legal-ownership view also available. | Constitution 1.1.0, Principle I and Scope of Records; data model for F01, F02, F05, F06, F15 | Confirmed (net-worth default confirmed 2026-11-28 in the F02 clarification) |
| R-061 | Full property management in the first version: tenancies, rent, deposits, maintenance tickets, staff, vendors, utilities, property tax, and P&L and yield per property. | F22 (expanded); Constitution 1.2.0 | Confirmed |
| R-062 | "it should also track property tax, bills( utilities, Maintaince, Society Bills ), and other obligations everything" | F10 (expanded to all obligations), F22; Constitution 1.2.0 | Confirmed |
| R-063 | All notification channels are supported (in-app, web push, Telegram, WhatsApp, SMS, plus email), each enabled or disabled by the user. Per-alert-type control and minimal-content defaults on third-party channels are assumptions derived from Principle X. | F10; Constitution 1.3.0, Principle X | Confirmed |
| R-064 | "a month's statements closed in under 30 minutes; under 3 seconds per categorisation decision" | Constitution Principle V (binding) | Confirmed |
| R-065 | "test coverage of 100% this is non negotiatble". Interpreted as 100% line and branch coverage of first-party backend and frontend code, with a reviewed exclusion list (generated code, migrations, configuration). | Constitution Principle IX (non-negotiable) | Confirmed (interpretation of line + branch awaiting confirmation) |
| R-066 | "Personal Finance and Company Finance should be seprate" | Constitution 1.5.0 (Scope of Records: personal vs company boundary) | Confirmed |
| R-067 | "we can skip GST module for now but will build it later not now and talk about it later" | F21 deferred; Constitution 1.5.0 | Confirmed (deferred) |

## Carried forward from the owner's master brief (already stated earlier)

| ID | Source | Requirement | Where it lives |
|---|---|---|---|
| B-001 | Brief §3 | Never invent figures; distinguish verified, inferred and estimated values; keep source references; maintain an audit trail | Principle II |
| B-002 | Brief §3 | No double counting of transfers, card payments or loan principal | Principle II |
| B-003 | Brief §3, §14 | Never initiate payments; never store credentials, OTPs or CVVs; no external sharing without authorisation | Integrity & Safety Constraints |
| B-004 | Brief §3 | INR reporting currency; Indian financial year | Scope of Records |

## Proposed targets awaiting confirmation

| ID | Proposal | Origin |
|---|---|---|
| P-001 | Monthly statement close in under 30 minutes | Phase B plan §7.1 |
| P-002 | Under 3 seconds per categorisation decision, with bulk actions | Derived from the Phase A volume of UPI payments |
