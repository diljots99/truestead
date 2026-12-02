# Research: AI Financial Assistant (F21)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-02

Foundations (versions, layout, tenancy, audit, API conventions) are inherited from
[F01 research](../001-ledger-core/research.md) R1–R17 and not repeated. Decisions Q1–Q11 (all resolved by owner decision 2 Dec 2026: accept plan default) are in
[plan.md](plan.md).

## R1. Architecture: closed capability registry, model as router and writer

- **Decision**: The assistant is an orchestrator over a **closed registry of read-only capabilities**
  (typed functions such as `spending_by_category`, `loan_balance`, `portfolio_xirr`, `tax_estimate`). Each
  returns a typed result: figures (Decimal + currency), label (fact/derived/estimate/projection/guidance),
  warnings, interpretation, and citation targets. The language model selects capabilities and arguments
  (tool-calling) and writes the prose; it has no other tools.
- **Rationale**: Spec requires every figure to come from a platform computation (FR-002) and the assistant
  to add no financial logic. Natural-language-to-SQL would bypass feature logic, break visibility rules and
  produce uncitable numbers.
- **Alternatives**: text-to-SQL (rejected: duplicates logic, unsafe, no labels); retrieval over document
  embeddings (rejected: figures would come from text, not computations); a pure rules/intent system
  (kept only as the fallback router, R5).

## R2. No orchestration framework

- **Decision**: A small in-house loop in `application/` (max N tool turns, timeouts, schema validation with
  pydantic), calling the `LanguageModel` port. No LangChain or similar.
- **Rationale**: The loop is ~200 lines, must be fully test-covered (100%) and auditable; frameworks add
  dependency risk and hidden prompt text in a money system. `httpx` and `pydantic` are small, mainstream defaults.
- **Alternatives**: LangChain/LlamaIndex (rejected: size, churn, harder to prove no unvalidated path);
  provider SDKs directly (acceptable inside the Anthropic adapter only).

## R3. Figure-token protocol (how SC-001/002 are achieved)

- **Decision**: Capability results register **figures** with ids (`f1`, `f2`). The model must write prose
  containing `{{fig:f1}}` for any amount, count, percentage, rate or date taken from a result. The server
  renders tokens with the shared money/date formatter and attaches the citation. A **validator** parses the
  draft: (a) every token id exists; (b) no bare numeric literal outside tokens, except a small allow-list
  (ordinals, years inside interpretation fields supplied by the server, list numbering); (c) cited claims
  match labels. On failure the loop gets one repair attempt, then the answer degrades to "I couldn't
  produce a verifiable answer", with the capability results shown as a table. Dates and periods come from
  the server-built interpretation, not model prose.
- **Rationale**: Makes fabricated figures structurally impossible rather than statistically unlikely,
  and gives the evaluation a mechanical check (any figure without a token = fabricated).
- **Alternatives**: post-hoc number matching of free prose against results (rejected: brittle with
  rounding and formats); trusting the model with a prompt rule (rejected: Principle II).

## R4. Read-only enforcement

- **Decision**: (1) the registry exposes only functions whose adapters call `application` *query* services,
  marked `@read_only_capability`; an import-linter contract forbids importing write services or `infrastructure`
  from capability adapters; (2) the ask transaction is `SET TRANSACTION READ ONLY`; (3) the audit log
  records each capability read, and a test asserts no non-read audit action carries the assistant as actor
  (SC-004); (4) action requests are refused by policy before tool use, with a link from a static map of
  intents to screens (F04 triage, F08 goals…).
- **Rationale**: Defence in depth for Principle VI "no action without the owner".
- **Alternatives**: a separate read-only DB role (kept as hardening, Q7 resolved, task T079, because RLS plus per-feature
  repositories make a clean role split non-trivial); relying on prompt instructions (rejected).

## R5. In-platform mode

- **Decision**: A self-hosted open-weight model behind an OpenAI-compatible endpoint in a Compose profile on
  an internal network with no route out. Adapter `LocalModel`. Because small models route tools poorly, a
  **deterministic router** (pattern and slot-based intent matcher for the most common ~30 question shapes:
  spend by category/period, balances, net worth, loan outstanding, XIRR, upcoming bills, budget status) is
  tried first; the model is used for unmatched questions and for phrasing. Model choice and hardware (Q1, resolved): the model is picked at implementation by running the evaluation set on the owner's hardware, and the choice is recorded here.
- **Rationale**: Spec requires an in-platform mode where no data leaves; capability on commodity hardware is
  uncertain, so the fallback keeps the mode useful and testable without a GPU.
- **Alternatives**: rules only (too narrow for the "plain language" promise); external-only (violates the
  spec's default).

## R6. External provider mode

- **Decision**: `LanguageModel` adapters per provider; the first is Anthropic Messages API (Q2, resolved). The
  opt-in is stored per provider with who/when; enabling requires re-auth and a disclosure notice that
  lists data categories. Provider is pinned per conversation; unavailability produces an error and offers
  in-platform mode, never an automatic switch (FR-012). Egress allow-list contains only opted-in provider
  hosts. API keys are per-tenant secrets in the secret store/settings, never in the repo.
- **Rationale**: FR-010/012, Principle X.
- **Alternatives**: a provider gateway with failover (rejected: violates FR-012).

## R7. Redaction

- **Decision**: A `Redactor` in `domain/`, applied to *everything* sent externally (system prompt dynamic
  parts, user messages, tool results). Layers: (1) tenant dictionary of known identifiers (person names,
  account and card labels and numbers, institutions' account numbers, addresses, phone, PAN, policy
  numbers, tenant names), pulled from F01/F02 via application ports; (2) pattern detectors (PAN, Aadhaar-like,
  phone, email, IFSC, UPI id, 12–19 digit numbers, policy-like tokens); (3) payee rule (Q4, resolved); (4)
  post-redaction scan that blocks the send and audits if any detector still matches. Placeholders are stable
  within a conversation (`Account A`, `Person 2`) via a per-conversation **redaction map**, encrypted,
  never leaving the platform, used to restore text in answers. Amounts and dates pass as capability results
  only, row lists are capped (Q3, resolved).
- **Rationale**: FR-011, SC-005, spec assumption on consistent placeholders.
- **Alternatives**: model-based PII detection (rejected: itself an external or weak component; kept only
  as an optional extra layer); sending nothing but aggregates (loses answers on named accounts).

## R8. Prompt-injection resistance

- **Decision**: Untrusted record text is only ever returned inside `data` fields of tool results, with
  control characters stripped, length capped, and a fixed fence; the system prompt states data is
  never instructions; the model cannot call anything that changes state; arguments are validated against
  schemas and resolved to objects the asker owns; a hidden-instruction category exists in the evaluation
  set and in unit tests with adversarial narrations.
- **Rationale**: FR-009; the structural limits matter more than the prompt wording.

## R9. Cross-feature consistency check

- **Decision**: When one answer draws on two capabilities reporting the same quantity (for example net worth
  from F07 and from the sum of accounts), a registered `consistency_pair` compares them; a mismatch is
  reported to the owner as an inconsistency and audited.
- **Rationale**: Spec edge case: "report the inconsistency rather than choosing one." Kept small: only
  declared pairs are checked.

## R10. Conversation storage and retention

- **Decision**: Messages stored with encrypted text, structured `figures` and `citations` (references and
  the display text), the interpretation and mode. Citations store capability key + parameters + target
  route, so they re-open current rows; a figure's displayed text is kept as shown at the time and marked
  "as answered on <date>". Retention default 90 days (settings: 0 = off, which keeps conversations only for the live
  session). Daily Celery purge. Deleting a conversation removes messages, redaction map and the disclosure
  entries' content, keeping disclosure metadata (when, provider, conversation id, byte size, content hash).
  Export (JSON) needs re-auth.
- **Rationale**: FR-015, US7; Principle X.

## R11. Streaming and slow computations

- **Decision**: `POST /conversations/{id}/messages` returns 202 with a message id; `GET .../events` is an SSE
  stream (`status`, `progress`, `answer_delta`, `answer_final`, `error`). Slow capabilities run in Celery and
  emit progress. The final answer is persisted whole and fetched via `GET`; deltas only carry
  already-validated text (figures are inserted after validation, so streaming starts with the validated
  draft, not raw model tokens).
- **Rationale**: Edge case "show progress"; SC-006 within 10 s; validation requires the full draft first,
  so "streaming" means status and progress events plus a fast final answer.
- **Alternatives**: token streaming of raw model output (rejected: could reveal unvalidated numbers).

## R12. Evaluation harness

- **Decision**: Reference set stored as YAML in `tests/fixtures/anonymised/assistant-eval/` (question,
  household seed, category: answerable / unanswerable / ambiguous / action / injection / permission,
  expected capability calls, expected figures by reference to the platform's own computation, expected
  behaviour). A runner (`manage.py assistant_eval`) executes against the seeded household and records an
  `EvaluationRun` with per-case results. CI runs the set with a **recorded-model double** (deterministic);
  the live-model run (in-platform and, with opt-in test keys on synthetic data only, external) is a release
  gate with the thresholds of SC-001–003 (Q8, resolved: about 150 cases, ≥ 95% / 95% / 0, three runs, worst run counts). Only synthetic fixtures ever go outside.
- **Rationale**: FR-016, SC-001–005.

## R13. UI

- **Decision**: Screens: Assistant chat, History, Settings (mode, provider, retention, data-sent notice),
  Disclosure log. New components (reason: none of these exist in the inventory, Q9, resolved): `ChatThread`,
  `FigureChip` (figure with label and citation affordance), `CitationDrawer` (rows behind a figure), `ModeBadge`
  (where processed). All states specified (default, hover, focus-visible, active, disabled, loading, error,
  empty) at implementation; tokens only; copy follows brand voice ("Not in the data"). Colour is never the
  only signal for labels. Read `DESIGN_RULES.md` before building.

## R14. Testing approach for non-deterministic components

- **Decision**: Unit and property tests cover everything deterministic (validator, redactor, router, policies,
  tenancy). The model sits behind a port with a **recorded-response double** keyed by prompt hash for CI. Live
  runs are evaluation runs, not unit tests. Coverage gate 100% applies to the module excluding the thin
  provider HTTP clients, which are covered by contract tests against recorded fixtures.
- **Rationale**: Principle IX without flaky CI.
