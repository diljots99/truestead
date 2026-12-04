# Roadmap

Last updated: 2026-12-01.

Truestead is built in six stages. Each stage depends on the one before it: nothing can be categorised
before it is recorded, and nothing can be forecast before it is categorised. Within a stage, features
are built in the order listed.

## Progress

| Phase | Status |
|---|---|
| Requirements (R-001 to R-067) | ✅ Captured |
| Constitution | ✅ v1.6.0 (UI & Brand Consistency added) |
| Specifications (21) | ✅ Written |
| Clarification | ✅ 20 of 21 (F18 AI assistant pending) |
| F01 plan, tasks and analysis | ✅ Done; 0 critical or high issues |
| F01 implementation | ⏳ Next |

## Build order

### Stage 1: Foundation

Record everything, prove everything.

| Feature | Spec | Status |
|---|---|---|
| F01 Ledger core | [001](../specs/001-ledger-core/) | Planned and tasked |
| F02 Accounts & reconciliation | [002](../specs/002-account-management/) | Specified |
| F09 Document vault | [003](../specs/003-document-vault/) | Specified |
| F03 Statement & email ingestion | [004](../specs/004-statement-ingestion/) | Essentials built; open items in [pending work](pending-work.md) |

### Stage 2: Control

Know where the money goes and what is owed.

| Feature | Spec | Status |
|---|---|---|
| F04 Categorisation & budgets | [005](../specs/005-categorisation-budgets/) | Specified |
| F19 Credit cards | [006](../specs/006-credit-cards/) | Specified |
| F05 Loans | [007](../specs/007-loan-management/) | Implemented (backend and core screens; see pending work) |
| F10 Bills, obligations & subscriptions | [008](../specs/008-bills-obligations/) | Backend built, essentials of the screens built; open items in [pending work](pending-work.md) |
| F06 Investment portfolio | [009](../specs/009-investment-portfolio/) | Specified |

### Stage 3: Insight

See the whole picture.

| Feature | Spec | Status |
|---|---|---|
| F07 Net worth dashboard | [010](../specs/010-net-worth-dashboard/) | Built (Q1 member attribution still open: the plan default is used; see [pending work](pending-work.md)) |
| F17 Financial reports | [011](../specs/011-financial-reports/) | Implemented in part (see [pending work](pending-work.md#011-financial-reports)) |
| F11 Cash flow forecast | [012](../specs/012-cash-flow-forecast/) | Implemented in part (see [pending work](pending-work.md#012-cash-flow-forecast)) |
| F12 Financial health score | [013](../specs/013-financial-health-score/) | Specified |

### Stage 4: Planning

Decide what to do next.

| Feature | Spec | Status |
|---|---|---|
| F08 Financial goals | [014](../specs/014-financial-goals/) | Specified |
| F13 EMI optimizer | [015](../specs/015-emi-optimizer/) | Specified |
| F14 Tax planner | [016](../specs/016-tax-planner/) | Specified |

### Stage 5: Records & property

Keep the paperwork of a household in one place.

| Feature | Spec | Status |
|---|---|---|
| F15 Asset register & warranties | [017](../specs/017-asset-register-warranty/) | Specified |
| F16 Insurance manager | [018](../specs/018-insurance-manager/) | Specified |
| F22 Property management | [019](../specs/019-property-management/) | Specified |
| F20 Credit score tracking | [020](../specs/020-credit-score-tracking/) | Specified |

### Stage 6: Assistant

| Feature | Spec | Status |
|---|---|---|
| F18 AI financial assistant | [021](../specs/021-ai-financial-assistant/) | Specified; clarification pending |

The assistant comes last on purpose: it can only explain figures that the rest of the system
already records and proves.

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
