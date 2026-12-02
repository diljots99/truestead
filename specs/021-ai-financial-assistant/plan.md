# Implementation Plan: AI Financial Assistant

**Branch**: `021-ai-financial-assistant` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/021-ai-financial-assistant/spec.md`

## Summary

F21 lets the owner ask plain-language questions and get answers composed only from the platform's own
read-only computations, with a citation on every figure, "not in the data" when the data cannot answer,
and no ability to change anything. It adds no financial logic (spec Assumptions); it is a read-only
orchestration layer over the other features.

The approach (see [research.md](research.md)):

- A new backend module `pfm.assistant` (domain / application / infrastructure / api layers, Principle VII).
- **The model never writes figures.** It chooses *capabilities* from a closed, read-only registry and writes prose containing
  *figure tokens* (`{{fig:f1}}`). The server fills each token from a capability result, so every number is
  computed by a platform feature and carries a citation (SC-001, SC-002). An answer validator rejects any
  numeric literal in prose that is not a token, and retries or falls back to "not in the data".
- Capabilities are thin adapters over other modules' `application` query services (never their tables,
  never write services). They run as the asking user, so F01 `AccountVisibility` and F20's credit-report
  rule apply unchanged (FR-013).
- Read-only is enforced three ways: the registry has no write capability; the answer transaction is
  `READ ONLY` at PostgreSQL level; the audit log is checked in tests for any non-read access (SC-004).
- Processing is off by default. Two modes behind one `LanguageModel` port: **in-platform** (a self-hosted
  open-weight model on the internal Docker network with no egress) and **external** (a per-provider opt-in
  with re-authentication, deterministic redaction, and a disclosure log of the exact outbound payload).
- Text from records (narrations, document text, notes) is wrapped as typed, escaped *data* in tool
  results, never placed in the instruction channel, and cannot add capabilities (FR-009).
- Quality is gated by a maintained reference evaluation set run by a management command and in CI.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend), as F01 (research R1)

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 + Redis 7 (retention purge, slow
  capabilities), `httpx` (provider and local-model clients), `pydantic` v2 (structured model output and
  tool schemas), `cryptography` (field-level encryption of conversation text and redaction maps).
  No LLM orchestration framework (see research R2).
- In-platform model runtime: an OpenAI-compatible inference server container (llama.cpp server or vLLM;
  chosen at implementation per R5, decision Q1) reachable only on an internal Compose network.
- External provider: Anthropic Messages API behind the `LanguageModel` port as the first adapter (R6, Q2).
- Frontend: Next.js 16 App Router, React 19, generated OpenAPI client, Server-Sent Events for streaming.

**Storage**: PostgreSQL 17 (new tenant-scoped tables with RLS, see data-model.md); Redis for Celery and
short-lived progress state; no new object storage.

**Testing**: pytest, pytest-django, Hypothesis (redaction round-trip, token validator), Testcontainers-Postgres,
schemathesis (contract), import-linter, a recorded-model test double for deterministic CI, the evaluation
runner (R12); Vitest + Playwright (frontend). 100% line and branch coverage on `backend/pfm/assistant/`, excluding only the thin provider HTTP clients, which are covered by contract tests on recorded fixtures (research R14; same style of narrow exclusion as F01 R17).

**Target Platform**: Linux containers; the inference container is optional and profile-gated
(`docker compose --profile assistant`). The PWA shows the assistant only when a mode is chosen.

**Project Type**: Web application (extends the existing Django API + Next.js repository)

**Performance Goals**: at least 95% of reference-set answers in under 10 s (SC-006) end to end for in-platform and external
modes; first tokens streamed within 2 s; capabilities are bounded by their feature's own budgets; slow
capabilities (large reports) run as tracked jobs with progress events (spec edge case).

**Constraints**:
- No figure in an answer without a capability result and citation (FR-002).
- No record change and no outbound call carrying household data in in-platform mode (SC-004, SC-005).
- No unredacted identifier in external payloads; nothing external without explicit per-provider opt-in.
- Money as decimal strings plus currency; never floats, including in tool results the model sees.
- No PII in logs; prompts and answers are encrypted at rest and excluded from application logs.

**Scale/Scope**: one household, tens of questions a day; reference set of 50 answerable, 30 unanswerable,
plus ambiguous, action-request and hidden-instruction cases (about 150 cases, Q8).

Open questions Q1–Q11 were resolved by the owner on 2 Dec 2026 (accept plan default); see "Decisions on Open Questions" below.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F21 complies | Result |
|---|---|---|
| I. Single source of truth | No financial data is copied or computed here. Figures come only from other modules' query services via the capability registry. Cross-feature inconsistency is detected and reported, not resolved (spec edge case; R9). Conversations store citations (references), not recomputed values, plus the figure text as displayed at the time (R10). | Pass |
| II. Facts accurate and provable | Figures are inserted by the server from `Decimal` capability results (never model-produced). Labels (fact, derived, estimate, projection, guidance) are copied from the source feature. Interpretations (dates, accounts, scope) are returned with every answer. | Pass |
| III. Evidence-first | Not an ingestion feature. Citations deep-link to the transactions, holdings and documents that back a figure. | Pass (scope) |
| IV. Categorise, plan, budget | Reads categories, budgets and goals; changes none. Requests to categorise are declined with a link to the F04 triage queue. | Pass |
| V. Works, easy to use | Chat with clear states, clarifying questions, progress for slow work, plain-language declines. | Pass |
| VI. Guidance never acts | Read-only registry, read-only DB transaction, audit check, refusal of payment, trade and change requests, no product recommendations, projections labelled. External AI is opt-in with redaction. This is the primary principle for F21. | Pass |
| VII. Modular monolith | New `assistant` module with four layers. It imports other modules only through `pfm.<module>.application`. A new import-linter contract forbids importing any `infrastructure` or write service. Capabilities are registered by each feature's adapter, listed in contracts/capabilities.md. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) written first; decimal-string money; cursor pagination; Idempotency-Key on creating POSTs; RFC 9457 problem details; `/api/v1/assistant`. Streaming is a documented SSE endpoint. | Pass |
| IX. Test-proven correctness | Test-first. Evaluation set is a release gate. Hypothesis for redaction and the figure-token validator. A recorded-model double makes CI deterministic; live-model evaluation runs on demand and before release. Isolation tests per endpoint. | Pass |
| X. Security and privacy | Off by default; per-provider opt-in with re-auth; redaction before send; disclosure log; field-level encryption of conversation content and the redaction map; audit of questions, capabilities read and disclosures; no egress for the in-platform container; export and delete under re-auth. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; settings, opt-in and keys per tenant; no shared conversation or model state; evaluation reference data is shared read-only. | Pass |
| XII. UI and brand | UI uses tokens and the component inventory; the chat uses existing components where possible; new components (ChatThread, FigureChip, CitationDrawer) carry written reasons and all states in ui-notes (R13). `DESIGN_RULES.md` is followed. | Pass (see R13 and Q9) |
| Money and ledger rules | The assistant never rounds or sums. It prints the capability's exact decimal and formats via the shared money formatter. | Pass |
| Technology stack | Within the mandated stack. New containers (inference server) are optional and profile-gated. Adding `httpx` and `pydantic` is a default-level addition justified in R2. | Pass |

**Gate result**: Pass. No violations. Complexity Tracking is empty.

### Threat assessment (Principle X, ASVS L2)

| Threat | Mitigation |
|---|---|
| Prompt injection via narrations, document text or notes (FR-009) | Record text appears only inside typed `data` fields of tool results, escaped and length-capped, never in system or user turns. The model has no write or network capability to abuse. A hidden-instruction suite in the evaluation set (R12). The validator accepts only server-built figures. |
| Model fabricates figures (SC-002) | Figure-token protocol and numeric-literal validator (R3). A failed validation never reaches the user as a figure. |
| Data exfiltration to an external provider | Off by default; per-provider opt-in; re-auth; redaction (R7); exact payload logged; provider fixed per opt-in; no automatic failover; egress allow-list contains only the opted-in provider host; in-platform inference container has no external network. |
| Redaction miss (identifier leaks) | Layered: dictionary of the tenant's known identifiers first, then pattern detectors (PAN, Aadhaar-like, phone, card/account numbers, IFSC, email, UPI ids, policy numbers), then a post-redaction scan that blocks sending on any match. Hypothesis tests and the SC-005 evaluation check. See Q4 for names of merchants. |
| Cross-household or cross-member access (SC-007) | Capabilities run as the asker with tenant-scoped repositories and RLS; the model cannot pass a tenant or user id; capability arguments are validated against a schema and resolved to owned objects. Isolation tests on every endpoint. |
| Unintended writes (SC-004) | No write capability exists; `SET TRANSACTION READ ONLY`; DB role for the assistant path has SELECT only on read models where practical (Q7); audit assertion in tests. |
| Conversation content as a data store | Encrypted at rest; retention purge; permanent delete after confirmation; export needs re-auth; disclosure log keeps only metadata after deletion (FR-015). |
| Prompt and answer leakage in logs | Logs carry ids, sizes and timings only; structured-logging allow-list as in F01. |
| Denial of wallet or runaway loops | Per-turn capability call limit, per-day question and token budgets, timeouts; limits surfaced to the owner. |
| Replay and double submission | Idempotency-Key on creating POSTs (conversation, message). |

## Project Structure

### Documentation (this feature)

```text
specs/021-ai-financial-assistant/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R14
├── data-model.md        # Phase 1: tables, rules, state transitions
├── quickstart.md        # Phase 1: validation scenarios
├── contracts/
│   ├── openapi.yaml     # Phase 1: /api/v1/assistant contract
│   ├── capabilities.md  # Phase 1: read-only capability registry (internal contract with F01–F20)
│   └── model-protocol.md# Phase 1: figure-token protocol, provider and redaction contracts
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/assistant/
├── domain/              # intent and refusal policy, figure-token protocol and validator, redaction engine,
│                        #   interpretation model, clarification rules (no Django)
├── application/         # services: AskService, ConversationService, SettingsService, DisclosureService,
│                        #   RetentionService; ports: LanguageModel, CapabilityRegistry, Redactor, Clock;
│                        #   capability descriptors and result types (public interface for feature adapters)
├── infrastructure/      # models, repositories, migrations (RLS), model adapters (local, anthropic),
│                        #   Celery tasks (purge, slow capabilities), eval runner
└── api/                 # DRF views, serializers, SSE stream, routes

backend/pfm/<each feature>/application/assistant_capabilities.py   # one adapter file per feature, read-only
backend/tests/{unit,property,integration,contract,isolation,eval}/assistant/
tests/fixtures/anonymised/assistant-eval/                          # reference set (questions + expectations)

frontend/src/app/assistant/                       # chat, history, settings (mode and provider), disclosure log
frontend/src/components/assistant/                # ChatThread, FigureChip, CitationDrawer, ModeBadge
docker-compose.yml                                # adds profile `assistant`: inference service on an internal network
.importlinter                                     # adds assistant contracts
```

**Structure Decision**: Same layout as F01. Per-feature capability adapters live in each feature's
`application` package (so a feature owns how it is read) and register with the assistant at start-up.
The assistant never imports a feature's internals.

## Feature numbering note

The spec's Depends-on list uses older feature numbers (F01–F22; its own input line calls this feature F18), while
the directories are `specs/001`–`022` (this feature is 021). The mapping between the two is not stated anywhere
in the docs, so Q11 was resolved by citing both forms as written in the spec. Module names in capability-adapter paths in tasks.md follow each feature's plan once confirmed (Q10).

## Decisions on Open Questions

| # | Question | Impact | Decision |
|---|---|---|---|
| Q1 | Which in-platform model and hardware? The owner's machine may have no GPU; a small local model may be weak at tool selection. | Quality of in-platform mode; Compose sizing | Resolved. Owner decision 2 Dec 2026: accept plan default. Interface fixed (OpenAI-compatible); model not named. Capability *routing* has a deterministic fallback (R5) so in-platform mode still works for common questions. Follow-up: pick the model at implementation by running the evaluation set on the owner's hardware and record it in research R5. |
| Q2 | Which external provider(s) to support first? | Adapter and egress allow-list | Resolved. Owner decision 2 Dec 2026: accept plan default. Anthropic adapter first; others later by the same port. Anthropic is the first provider. |
| Q3 | Is outbound external content allowed to include amounts and dates? Spec says "only as needed". | Privacy vs answer quality | Resolved. Owner decision 2 Dec 2026: accept plan default. Amounts and dates sent as tool results only; never raw transaction lists beyond the rows needed (cap), see R7. |
| Q4 | Are merchant and payee names identifiers to redact? "Swiggy" is public; a payee that is a person is not. | Redaction and answer coherence | Resolved. Owner decision 2 Dec 2026: accept plan default. Redact payees classed as individuals (F02 party type) and tenant-defined names; keep known public merchants from the shared institution/merchant catalogue. |
| Q5 | Should the assistant ever run what-ifs ("trip in March") by temporary scenario in F11? | Needs an F11 non-persisting what-if query | Resolved. Owner decision 2 Dec 2026: accept plan default. Assumed F11 exposes a stateless scenario computation (F11 plan not yet written); if not, the answer says it cannot project. Follow-up: F11 must expose the stateless what-if (task T078). |
| Q6 | Daily question and token budget defaults and who pays for external usage. | Cost control | Resolved. Owner decision 2 Dec 2026: accept plan default. 100 questions/day, 200k external tokens/day per household, adjustable. |
| Q7 | Can read-only be enforced by a separate PostgreSQL role for assistant reads? Depends on RLS and repository design in each feature. | Defence in depth | Resolved. Owner decision 2 Dec 2026: accept plan default. `SET TRANSACTION READ ONLY` plus audit assertion in v1; role-level split as a hardening task. Follow-up: role-level read-only split is a hardening task (T079). |
| Q8 | Size and ownership of the reference evaluation set, and the acceptance threshold for live-model runs (non-deterministic). | Release gate | Resolved. Owner decision 2 Dec 2026: accept plan default. About 150 cases; live run needs ≥ 95% / 95% / 0 per SC-001–003; run 3 times, worst run counts. |
| Q9 | Does the design system (F22) already define chat, citation and "figure chip" components? | UI component reuse (Principle XII) | Resolved. Owner decision 2 Dec 2026: accept plan default. Assume not; new components justified in R13, reconcile when F22 is planned. Follow-up: register the new components in the F22 design system (T080). |
| Q10 | The F07/F12/F13/F14 and others' capability list depends on their not-yet-written plans. | Capability catalogue | Resolved. Owner decision 2 Dec 2026: accept plan default. contracts/capabilities.md lists intended capabilities by feature; each feature's plan must confirm its query service. Follow-up: each feature confirms its query service (T078). |
| Q11 | Authoritative map from the spec's old F-numbers to the `specs/NNN` directories (the spec calls this feature F18 and itself uses F01–F22). | Traceability of capability adapters | Resolved. Owner decision 2 Dec 2026: accept plan default. Tasks cite both forms as written in the spec. Tasks cite both numbering forms as written in the spec. |

## Post-Design Constitution Re-check

- **data-model.md**: every table has `tenant_id` and RLS; conversation text and redaction maps are
  encrypted; the disclosure log keeps metadata after content deletion; no financial values stored as
  facts (only display text with citations).
- **contracts/**: decimal-string money, cursor pagination, Idempotency-Key, problem details, SSE documented;
  capability contract is read-only by construction.
- **quickstart.md**: covers read-only, injection, redaction, opt-in and withdrawal, isolation and the eval gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
