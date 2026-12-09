# Roadmap

Last updated: 2026-12-07. Source of truth for task counts: the `tasks.md` in each `specs/NNN-*/`
folder on `main`. Deferred work is in [pending-work.md](pending-work.md); how to continue is in
[handoff.md](handoff.md).

Truestead is built in six stages. Each stage depends on the one before it: nothing can be categorised
before it is recorded, and nothing can be forecast before it is categorised. Within a stage, features
are built in the order listed.

## Progress

| Phase | Status |
|---|---|
| Requirements (R-001 to R-067) | Captured |
| Constitution | v1.8.0 (live PR and small commits rule added) |
| Specifications (22) | Written; clarification done for all except F18 AI assistant (021) |
| Plans, tasks, analysis and owner decisions for 005 to 021 | Done and merged (PRs 1 to 34); 6 questions still open, listed in [handoff.md](handoff.md) |
| Implementation 001 to 015 | On `main`: essentials built, tails deferred (table below) |
| Implementation 016 and 017 | Started; draft PRs 58 and 59; stopped by a weekly usage limit |
| Implementation 018 | Built; PR 62 |
| Implementation 019 to 022 | Not started |

"Done" below means tasks ticked in `tasks.md` out of the total. Unticked tasks are mostly Playwright
runs, usability and performance runs, live services and tooling that need a running stack or people;
each is listed with what it needs in [pending-work.md](pending-work.md). A few are real feature gaps
and are called out.

## Build order

### Stage 1: Foundation

Record everything, prove everything.

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F01 Ledger core | [001](../specs/001-ledger-core/) | 106 / 111 | Implemented. Open: T107 reverse a reversal, T108 and T109 two frontend pieces, T110 e2e, T111 run on PostgreSQL 17 and MinIO |
| F02 Accounts & reconciliation | [002](../specs/002-account-management/) | 93 / 132 | **Partly built.** Not built: US6 cash counts, US7 account lifecycle, US1 and US3 foreign-currency rates (ECB), plus the isolation, acceptance and polish tasks T119 to T132 |
| F09 Document vault | [003](../specs/003-document-vault/) | 129 / 138 | Essentials built (PR 36); open tasks in pending work |
| F03 Statement & email ingestion | [004](../specs/004-statement-ingestion/) | 63 / 71 | Essentials built (PR 38); the other eight need tooling, a stack or the owner's accounts |

### Stage 2: Control

Know where the money goes and what is owed.

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F04 Categorisation & budgets | [005](../specs/005-categorisation-budgets/) | 139 / 150 | Essentials built (PR 40); open question Q1 |
| F19 Credit cards | [006](../specs/006-credit-cards/) | 110 / 117 | Essentials built (PR 39) |
| F05 Loans | [007](../specs/007-loan-management/) | 119 / 128 | Essentials built (PR 41) |
| F10 Bills, obligations & subscriptions | [008](../specs/008-bills-obligations/) | 143 / 155 | Essentials built (PRs 47 and follow-ups); real email, Telegram and push untested against live services |
| F06 Investment portfolio | [009](../specs/009-investment-portfolio/) | 127 / 145 | Built in three slices (PRs 43, 46, 50); live price feeds and some screens open |

### Stage 3: Insight

See the whole picture.

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F07 Net worth dashboard | [010](../specs/010-net-worth-dashboard/) | 85 / 97 | Built (PR 45); Q1 member attribution open, plan default used |
| F17 Financial reports | [011](../specs/011-financial-reports/) | 72 / 98 | Partly built (PR 48); see [pending work](pending-work.md#011-financial-reports-f11) |
| F11 Cash flow forecast | [012](../specs/012-cash-flow-forecast/) | 118 / 133 | Built (PR 51); tests to close repo-wide coverage gaps merged (PR 55) |
| F12 Financial health score | [013](../specs/013-financial-health-score/) | 70 / 76 | Built (PR 49); Q14 open, plan default used |

### Stage 4: Planning

Decide what to do next.

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F08 Financial goals | [014](../specs/014-financial-goals/) | 106 / 116 | Essentials built (PR 53) |
| F13 EMI optimizer | [015](../specs/015-emi-optimizer/) | 80 / 93 | Essentials built (PR 54) |
| F14 Tax planner | [016](../specs/016-tax-planner/) | 111 / 147 on branch | **In progress**: draft PR 58, not on `main`. Engine, rule-set workflow, services, API and the planner screens are built; readers for Form 16, AIS and 26AS, live ledger and deposit facts, and the browser tests are deferred (see pending-work) |

### Stage 5: Records & property

Keep the paperwork of a household in one place.

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F15 Asset register & warranties | [017](../specs/017-asset-register-warranty/) | In progress | Backend built and tested (PR 59); register, detail, suggestions, warranties and settings screens; cover, claim, vehicle and property screens and e2e deferred; OQ1 open |
| F16 Insurance manager | [018](../specs/018-insurance-manager/) | 92 / 114 | Essentials built (PR 62); Q8 branch omitted |
| F22 Property management | [019](../specs/019-property-management/) | 87 / 189 | Owner-side backend with real ledger, asset and obligations adapters, late fees, receipts, forms and screens. Guest portal, notifications and recharge posting deferred (see pending work). OQ-14 interim rule |
| F20 Credit score tracking | [020](../specs/020-credit-score-tracking/) | 75 / 118 | Backend built at 100% coverage; reports, flags, history and suggestions screens; real-layout readers wait on owner samples (PR 63) |

### Stage 6: Assistant

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F18 AI financial assistant | [021](../specs/021-ai-financial-assistant/) | 0 / 81 | Planned and tasked; clarification pending |

The assistant comes last on purpose: it can only explain figures that the rest of the system
already records and proves.

### Throughout

| Feature | Spec | Tasks done | Status |
|---|---|---|---|
| F22 Design system | [022](../specs/022-design-system/) | 22 / 32 | Token generator and CI check, raw-value lint rule, 25-component set with tests, Money (compact form), Freshness, status history, assistant patterns, dev gallery, density and theme toggles. Playwright, axe, usability and Figma items deferred (see pending work) |
| F24 UPI ids and counterparty people | [024](../specs/024-counterparty-people/) | 12 / 14 | UPI ids on accounts and people, People table at `/payees`, roles and notes, many meanings per payment, running balances, own-account UPI detection in transfer matching. Browser checks and e2e deferred |

## Deferred

- **F21 GST**: deferred; personal and company finances are kept separate (constitution 1.5.0).
- **Settings and audit-log screens**: not yet requested.

## How to follow along

- Watch the repository for new specs, plans and pull requests.
- Each feature's folder under [`specs/`](../specs/) shows how far it has progressed: a `plan.md`
  means it is designed, a `tasks.md` means it is ready to build.

## Amendments other features must make for F08 (bills and obligations)

F08 defines ports; these features plug into them when they are built. Nothing in their spec folders was edited.

- **Loans (007) and credit cards (006)** implement `ObligationFeed` (`pfm.obligations.application.feed`): register the EMI or card bill once, then push the amount and paid status for each period. F08 never matches payments for obligations they own.
- **Categorisation (005)** implements `RecurringProposalFeed` (subscription suggestions) and publishes `budget` and `unusual_spending` alerts through `pfm.notifications.application.publish.publish_alert`.
- **Ingestion (004)** emits `BillRead` to `bill_reader.receive_bill` and publishes `import_result` alerts the same way.
- **The assistant connector** proposes changes through `/connector/pending-changes`; nothing it proposes applies until the owner confirms.
- Until those features exist, F08 runs on null adapters and the contract fakes in `backend/tests/fakes/`.
