<div align="center">

# Truestead

**Open-source, double-entry personal finance for Indian households, built in public with AI.**

*One true book for your household's money.*
*True, because every figure can be proven. Stead, as in homestead: everything a household owns,
owes, earns and spends, kept in one honest book of record.*

[![Status: pre-alpha](https://img.shields.io/badge/status-pre--alpha-orange)](docs/roadmap.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Built in public](https://img.shields.io/badge/built%20in-public-8A2BE2)](docs/building-with-ai.md)
[![Spec-driven with AI](https://img.shields.io/badge/spec--driven-Claude%20Code%20%2B%20Spec%20Kit-D97757)](docs/building-with-ai.md)
[![Coverage gate: 100%](https://img.shields.io/badge/coverage%20gate-100%25-brightgreen)](.specify/memory/constitution.md)

[What it is](#what-truestead-is) · [Features](#features) · [Architecture](#architecture) ·
[Built with AI](#built-with-ai) · [Getting started](#getting-started) · [Roadmap](#roadmap) ·
[Docs](docs/README.md) · [Contributing](CONTRIBUTING.md)

</div>

---

> [!IMPORTANT]
> **Truestead is under active development (pre-alpha).** All feature specifications, plans and task
> lists are written; features 001 to 013 are built in part and on `main`, and 014 onward are in
> progress or not started. Everything in this repository, from the constitution to the API contract,
> was produced in the open with an AI pair and a human owner making every decision. See the
> [roadmap](docs/roadmap.md) for status and the [handoff](docs/handoff.md) to continue the work.

## Deploy it

On any Linux server with Docker: see [deploy/README.md](deploy/README.md).

## What Truestead is

Most personal-finance apps are expense trackers: they import transactions, guess categories and draw
charts. The numbers drift, transfers get counted twice, and nothing can be proven.

Truestead is built the other way round. It starts from a **real double-entry ledger** and treats every
figure as a fact that must be traceable to evidence:

- **One source of truth.** Every savings account, card, loan, investment, policy, asset and property
  lives in one ledger. Every report and dashboard is computed from it, never kept as a separate copy.
- **Provable facts.** Every entry balances, records where it came from (a statement line, a receipt,
  your own entry) and carries a status: *Verified*, *Derived*, *Inferred* or *Unknown*. Posted entries
  are never edited; mistakes are corrected by a linked reversal, so history is never lost.
- **Built for India.** INR to the paisa with exact decimal arithmetic, UPI narration parsing, Indian
  bank and card statement formats, EPF / PPF / NPS, gold loans and SGBs, old vs new tax regime, CIBIL.
- **Built for households.** Track what you are *responsible* for, not just what is in your name
  (a gold loan in a parent's name that you repay, a flat co-owned with a sibling). Members see only
  what they hold or pay for.
- **Guidance, never action.** Truestead explains and suggests. It never moves money, never pays a bill and
  never acts on your behalf.
- **Private by default.** Self-hosted, multi-factor sign-in, encrypted documents, an append-only
  hash-chained audit log, and no third-party data sharing without your explicit consent.

## Features

Twenty-one features, specified and sequenced into six build stages. Each links to its full
specification. Status as of 2026-12-04; task counts are ticked over total in each feature's
`tasks.md`. For the live picture and how to continue, see [docs/handoff.md](docs/handoff.md) and
[docs/roadmap.md](docs/roadmap.md).

| Stage | Feature | Spec | Status |
|---|---|---|---|
| **1. Foundation** | F01 Ledger core: double-entry journal, corrections by reversal, splits, transfers, recurring items, period locking | [spec](specs/001-ledger-core/spec.md) · [plan](specs/001-ledger-core/plan.md) · [tasks](specs/001-ledger-core/tasks.md) | Implemented (106 of 111 tasks) |
| | F02 Accounts & reconciliation | [spec](specs/002-account-management/spec.md) | Partly built (93 of 132 tasks) |
| | F09 Document vault | [spec](specs/003-document-vault/spec.md) | Essentials built (129 of 138) |
| | F03 Statement & email ingestion (PDF, CSV, Excel, email; Indian bank parsers) | [spec](specs/004-statement-ingestion/spec.md) | Essentials built (63 of 71) |
| **2. Control** | F04 Categorisation & budgets | [spec](specs/005-categorisation-budgets/spec.md) | Essentials built (139 of 150) |
| | F19 Credit cards | [spec](specs/006-credit-cards/spec.md) | Essentials built (110 of 117) |
| | F05 Loans (floating rates, EMI, foreclosure) | [spec](specs/007-loan-management/spec.md) | Essentials built (119 of 128) |
| | F10 Bills, obligations & subscriptions | [spec](specs/008-bills-obligations/spec.md) | Essentials built (143 of 155) |
| | F06 Investment portfolio (MF, stocks, FD, EPF/PPF/NPS, gold) | [spec](specs/009-investment-portfolio/spec.md) | Essentials built (127 of 145) |
| **3. Insight** | F07 Net worth dashboard | [spec](specs/010-net-worth-dashboard/spec.md) | Built (85 of 97) |
| | F17 Financial reports | [spec](specs/011-financial-reports/spec.md) | Partly built (72 of 98) |
| | F11 Cash flow forecast (30/60/90 days, 6 months) | [spec](specs/012-cash-flow-forecast/spec.md) | Built (118 of 133) |
| | F12 Financial health score | [spec](specs/013-financial-health-score/spec.md) | Built (70 of 76) |
| **4. Planning** | F08 Financial goals | [spec](specs/014-financial-goals/spec.md) | Essentials built (106 of 116) |
| | F13 EMI optimizer | [spec](specs/015-emi-optimizer/spec.md) | Essentials built (80 of 93) |
| | F14 Tax planner (old vs new regime) | [spec](specs/016-tax-planner/spec.md) | Planned and tasked |
| **5. Records & property** | F15 Asset register & warranties | [spec](specs/017-asset-register-warranty/spec.md) | Planned and tasked |
| | F16 Insurance manager | [spec](specs/018-insurance-manager/spec.md) | Planned and tasked |
| | F22 Property management (tenants, meters, rent and utility bills) | [spec](specs/019-property-management/spec.md) | Planned and tasked |
| | F20 Credit score tracking | [spec](specs/020-credit-score-tracking/spec.md) | Planned and tasked |
| **6. Assistant** | F18 AI financial assistant (explains, never acts) | [spec](specs/021-ai-financial-assistant/spec.md) | Planned and tasked; clarification pending |

Feature numbers (F01–F22) come from the [feature catalogue](docs/requirements/feature-catalogue.md);
spec folders are numbered in the order they were written. F21 (GST) is deliberately deferred.

## Architecture

Truestead is a **modular monolith**: one deployable Django API with strict internal module boundaries, a
Next.js front end that only renders and forwards, and PostgreSQL as the guardian of the ledger's rules.

```mermaid
flowchart LR
    subgraph Client
        PWA["Next.js 16 PWA<br/>(React 19, TypeScript strict)"]
    end
    subgraph API["Django 5.2 API  /api/v1"]
        direction TB
        common["common<br/>money · tenancy · idempotency"]
        identity["identity<br/>households · members · MFA"]
        audit["audit<br/>hash-chained log"]
        documents["documents<br/>encrypted storage"]
        ledger["ledger<br/>journal · templates · periods"]
        later["accounts · ingestion · budgets ·<br/>loans · investments · … (later)"]
    end
    PWA -- "generated OpenAPI client<br/>via same-site BFF" --> API
    API --> PG[("PostgreSQL 17<br/>triggers + row-level security")]
    API --> S3[("S3 or Azure Blob<br/>envelope-encrypted files")]
    API --> Q[["Celery + Redis<br/>recurring entries, imports"]]
```

Key design decisions (full reasoning in [docs/architecture.md](docs/architecture.md)):

| Concern | Decision |
|---|---|
| Money | `NUMERIC(19,4)` and Python `Decimal` only; floats are banned by lint rules in both back end and front end |
| Ledger integrity | Enforced **in the database**: a deferred trigger checks every entry balances per currency, posted rows are immutable, locked months reject postings |
| Corrections | Never edit; post a linked reversal and a replacement |
| Mutable data | Status, notes, category tags and links live in separate versioned or append-only tables, so posted entries stay untouched |
| Isolation | Every row carries `tenant_id`; fail-closed repositories plus PostgreSQL row-level security from the first migration |
| Audit | Every change writes a hash-chained audit record in the same transaction |
| API | Contract-first OpenAPI 3.1, decimal-string money, idempotency keys, RFC 9457 problem details, cursor pagination |
| Boundaries | `domain → application → infrastructure → api` layers per module, enforced by import-linter in CI |

### Tech stack

| Layer | Technology |
|---|---|
| Back end | Python 3.13, Django 5.2 LTS, Django REST Framework, drf-spectacular, django-allauth (TOTP + passkeys) |
| Front end | Next.js 16 (App Router), React 19, TypeScript strict, openapi-fetch, decimal.js |
| Data | PostgreSQL 17, Redis 7, S3-compatible or Azure Blob storage (SeaweedFS locally) |
| Jobs | Celery 5 |
| Testing | pytest, Hypothesis, Testcontainers, schemathesis, mutmut, Vitest, Playwright |
| Tooling | uv, pnpm, ruff, mypy, ESLint, import-linter, Docker Compose |

## Built with AI

Truestead is an experiment in **how far a disciplined human + AI pair can take a serious, correctness-
critical product**, and every step is in this repository for you to inspect.

The AI (Claude, through [Claude Code](https://claude.com/claude-code)) does the heavy lifting of
drafting, cross-checking and implementing. The human owner sets the rules, answers every open
question and approves every change. [GitHub Spec Kit](https://github.com/github/spec-kit) gives the
collaboration a repeatable shape:

```mermaid
flowchart LR
    R["Owner's words<br/>67 requirements"] --> C["Constitution<br/>12 principles"]
    C --> S["Specify<br/>21 specs"]
    S --> Q["Clarify<br/>57 questions<br/>answered by owner"]
    Q --> P["Plan<br/>research · data model ·<br/>API contract"]
    P --> T["Tasks<br/>test-first, traced"]
    T --> A["Analyze<br/>cross-check, fix"]
    A --> I["Implement<br/>100% coverage gate"]
    A -. "issues found" .-> P
```

**By the numbers, so far:**

| Artefact | Count |
|---|---|
| Owner requirements captured verbatim | 67 ([register](docs/requirements/requirements-register.md)) |
| Constitution principles (versioned, amended 6 times) | 12 ([constitution](.specify/memory/constitution.md)) |
| Feature specifications | 21 (~9,700 lines) |
| User stories / functional requirements / success criteria | 159 / 625 / 189 |
| Clarification questions resolved by the owner | 57 across 20 specs |
| F01 plan: research decisions / tasks | 17 / 106 |
| F01 cross-artefact analysis rounds | 2 (4 high + 7 medium issues found and fixed, then 0) |

**What keeps an AI-built finance app honest:**

- **A binding constitution.** Twelve principles (two non-negotiable) that every spec and plan must pass.
  The AI checks itself against them at every stage, and a violation stops the work.
- **The human decides.** Ambiguities are never guessed. The AI asks, offers a recommendation, and the
  owner answers; the answer is written back into the spec with a date.
- **Traceability.** Every task cites the requirement and the exact data-model field it implements; an
  automated check fails if any constrained field is uncited.
- **Proof over trust.** Test-first for money and ledger code, property-based tests (10,000+ runs
  nightly), real PostgreSQL in tests, mutation testing, and a 100% line-and-branch coverage gate.
- **No real data, ever.** Real statements stay outside the repo; `.gitignore` blocks them and only
  anonymised fixtures are allowed.

Read the full story, including prompts, workflow and lessons learned, in
**[docs/building-with-ai.md](docs/building-with-ai.md)**.

## Getting started

> [!NOTE]
> There is no runnable application yet. The commands below are the planned developer workflow from
> [F01's quickstart](specs/001-ledger-core/quickstart.md) and will work once F01's setup tasks land.

**Prerequisites:** Docker with Compose v2, Python 3.13 with [uv](https://docs.astral.sh/uv/),
Node 22 LTS with [pnpm](https://pnpm.io/).

```bash
git clone https://github.com/<your-account>/truestead.git
cd truestead
cp .env.example backend/.env   # never commit .env; see docs/local-development.md
cp frontend/.env.example frontend/.env.local
docker compose --env-file backend/.env up -d postgres redis storage

cd backend
uv sync
uv run --env-file .env python manage.py migrate
uv run --env-file .env python manage.py db_grants
uv run --env-file .env python manage.py seed_dev_household   # test household with sample accounts
uv run --env-file .env python manage.py runserver

# in a second terminal
cd frontend
pnpm install
pnpm generate:api    # TypeScript client from the OpenAPI contract
pnpm dev             # http://localhost:3000
```

Step-by-step guide, troubleshooting and a no-Docker route: [docs/local-development.md](docs/local-development.md).

**Quality gates** (all must pass before merge):

```bash
cd backend  && uv run pytest --cov --cov-branch --cov-fail-under=100
cd backend  && uv run lint-imports && uv run ruff check && uv run mypy .
cd frontend && pnpm test --coverage && pnpm exec playwright test
```

### Working on the specs with AI

The repository ships with the Spec Kit commands for Claude Code in [`.claude/skills/`](.claude/skills).
Open the project in Claude Code and run, for example:

```text
/speckit-clarify specs/021-ai-financial-assistant   # resolve open questions in a spec
/speckit-plan                                        # plan the active feature
/speckit-tasks                                       # break the plan into test-first tasks
/speckit-analyze                                     # cross-check spec, plan, tasks and constitution
/speckit-implement                                   # build it
```

See [docs/building-with-ai.md](docs/building-with-ai.md#reproduce-the-workflow) for the full workflow.

## Repository layout

```text
.
├── .claude/skills/            Spec Kit commands for Claude Code (specify, clarify, plan, tasks, analyze, implement)
├── .specify/
│   ├── memory/constitution.md The project's binding principles (v1.6.0)
│   ├── templates/             Spec, plan, tasks and checklist templates
│   └── scripts/powershell/    Helper scripts used by the commands
├── docs/
│   ├── README.md              Documentation index
│   ├── architecture.md        System design and key decisions
│   ├── building-with-ai.md    How this project is built with AI
│   ├── roadmap.md             Build order and progress
│   └── requirements/          Requirements register and feature catalogue
├── specs/NNN-feature/         One folder per feature: spec, clarifications, plan, data model, API contract, tasks
├── backend/                   Django API (arrives with F01)
├── frontend/                  Next.js PWA (arrives with F01)
└── tests/fixtures/anonymised/ The only place test data is allowed
```

## Roadmap

| Milestone | Scope | Status |
|---|---|---|
| M0 Design | Constitution, 21 specs, clarifications | ✅ Done (F18 clarification pending) |
| M1 Ledger | F01 plan, tasks, analysis | ✅ Done |
| M1 Ledger | F01 implementation | ⏳ Next |
| M2 Foundation | F02 Accounts, F09 Documents, F03 Ingestion | Planned |
| M3 Control | Budgets, cards, loans, bills, investments | Planned |
| M4 Insight & planning | Dashboard, reports, forecast, goals, tax | Planned |
| M5 Records & assistant | Assets, insurance, property, credit score, AI assistant | Planned |

Details and the reasoning behind the order: [docs/roadmap.md](docs/roadmap.md).

## Documentation

| Document | What it covers |
|---|---|
| [Documentation index](docs/README.md) | Where everything lives |
| [Architecture](docs/architecture.md) | Modules, data flow, ledger invariants, security model |
| [Building with AI](docs/building-with-ai.md) | The human + AI workflow, guardrails and lessons |
| [Roadmap](docs/roadmap.md) | Build order and progress |
| [Constitution](.specify/memory/constitution.md) | The rules every feature must follow |
| [Feature catalogue](docs/requirements/feature-catalogue.md) | Every feature and the requirements behind it |
| [Requirements register](docs/requirements/requirements-register.md) | The owner's requirements, word for word |
| [F01 quickstart](specs/001-ledger-core/quickstart.md) | Implemented (106 of 111 tasks) |
| [F01 API contract](specs/001-ledger-core/contracts/openapi.yaml) | Implemented (106 of 111 tasks) |

## Contributing

Contributions are welcome, from typo fixes to parsers for your bank's statement format. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) first: every change follows the spec-driven workflow, every feature
must pass the constitution, and **real financial data must never be committed**.

- 🐛 Found a bug or a gap in a spec? [Open an issue](../../issues/new/choose).
- 💡 Have an idea? Start a discussion or open a feature request.
- 🔒 Found a security problem? Please follow [SECURITY.md](SECURITY.md) and report it privately.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Disclaimer

Truestead is a record-keeping and planning tool. It is **not** financial, tax, legal or investment advice,
it is not affiliated with any bank or credit bureau, and it never initiates payments. Always confirm
important figures with the source institution and a qualified professional.

## License

[MIT](LICENSE) © 2026 Diljot Singh and contributors.
