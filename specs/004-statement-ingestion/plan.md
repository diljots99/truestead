# Implementation Plan: Statement & Email Ingestion

**Branch**: `004-statement-ingestion` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-statement-ingestion/spec.md`

## Summary

F03 turns the owner's real statements into verified ledger facts with as little typing as possible. A
statement arrives (uploaded, or collected from an authorised mailbox), its original goes to the vault, a
reader for that bank or card reads its lines, and a verification gate proves the lines add up to the
statement's own balances before anything is posted. Duplicates (the same file, overlapping periods,
entries already typed or created from alerts) are caught so nothing counts twice. UPI narrations are
broken into payee, VPA and reference. Statements that fail the gate post nothing and wait in review.

The approach (see [research.md](research.md)):

- A new **`pfm.ingestion` leaf module**. It stages everything in its own tables and reaches the vault, F02
  and the ledger only through their application layers. **Nothing reaches the ledger until one final
  transaction**, so a crash can never leave a half-posted statement.
- **One declarative reader engine** serves the eight built-in formats, household readers created through
  the assistant connector, and spreadsheet column mappings. A reader is data validated by a published
  JSON Schema, run by the platform's own pure-Python engine on RE2 (linear-time) patterns. The same file
  and reader always give the same result, and no AI is involved in routine imports.
- A pure-domain **verification gate** with exact decimals (running-balance chain, totals, or card totals)
  and no override. It reports the first line where the balance breaks.
- **Four levels of duplicate detection**: vault fingerprint, statement content signature, overlap trimming
  with occurrence-index matching (so identical same-day payments are never merged), and one-to-one
  matching to manual and alert entries within 3 days. Manual matches are always proposals.
- **Auto-post by default** when verified and decision-free, with a "posted today" list and undo by
  reversal; any account can be switched to one-click posting. Scanned, AI-read and first-statement imports
  are never auto-posted.
- **Email collection** through Gmail, Microsoft Graph or IMAP behind one port, with the owner's scope
  turned into a server-side query so out-of-scope mail is never fetched. Transaction **alert emails**
  post Inferred entries that the statement later confirms, corrects or flags.
- An **assistant connector**: an MCP server (a thin adapter over the public API) with owner-granted,
  scoped, revocable OAuth access, redacted statement text, and a save rule that every sample must pass the
  gate exactly. Optional direct AI reading uses the owner's own key and always goes to review.
- The API contract comes first: [contracts/openapi.yaml](contracts/openapi.yaml), the reader language in
  [contracts/reader-spec.schema.json](contracts/reader-spec.schema.json) and the connector in
  [contracts/assistant-connector.md](contracts/assistant-connector.md).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 to F09.

**Primary Dependencies**:
- Backend, existing: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth, Celery 5 and Redis 7,
  `cryptography`, `pypdfium2`, `openpyxl`, `xlrd`, `Pillow`, `defusedxml`, `boto3`.
- Backend, **new** (research R20): `google-re2`, `jsonschema`, `httpx`, `authlib`, `django-oauth-toolkit`,
  `mcp` (the connector adapter service), `beautifulsoup4`. GreenMail runs as a CI service only.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system. **No new dependency.**

**Storage**: PostgreSQL 17 (staging tables, readers, mailbox connections, with RLS on every tenant table);
the F09 object store for originals; Redis for Celery.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (gate, matching, overlap
trimming, determinism, UPI), Testcontainers-Postgres, `respx` (provider HTTP), GreenMail (IMAP),
schemathesis, import-linter; golden-file tests for every reader, using anonymised reference statements;
Vitest with Testing Library and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose), plus an `assistant-mcp` adapter container;
mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals** (from the spec's success criteria):
- A statement of up to 500 lines stored, read, verified and (if clean) posted in under 1 minute from
  upload (SC-009). Posting cost per entry is measured first (research R13).
- A representative month (about 300 transactions across 8 accounts) imported, verified and posted in
  under 5 minutes of owner time when nothing fails the gate (SC-002).
- In-scope statement emails imported within 24 hours of arrival in 99% of cases, and alert emails become
  transactions within 1 hour (SC-007, SC-007a): collection runs every 15 minutes.

**Constraints**:
- The gate cannot be bypassed; a failing statement posts nothing; posting is all or nothing (SC-003).
- Readers are data, deterministic, run on linear-time patterns, with no code and no AI in routine reads
  (FR-009a, SC-001a).
- Full account numbers are never stored or logged; only `last4` and a keyed blind index (FR-036).
- Out-of-scope email is never fetched (SC-007). Mailbox credentials, AI keys and OAuth tokens are
  encrypted or hashed and never returned.
- Statement content leaves the platform only to the owner's authorised assistant (redacted) or to the
  owner's own AI provider if they enable it (FR-035).
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household; 8–30 accounts; about 300 transactions a month; up to 5 years of
statements (about 1,800); eight starting formats plus household readers; one to a few mailboxes.

**Dependencies on other features**:
- F01 (posting, status, correction, periods), F02 (accounts, statements, clearing, transfer matching) and
  F09 (vault, saved passwords, page rendering, layout words) are required. The F09 public additions this
  plan needs are listed under "Changes to other modules".
- **The owner must supply anonymised reference statements** for the eight formats. Built-in readers and
  SC-001 cannot be accepted without them. This is the largest schedule dependency (research R18).
- F04 (categorisation), F19 (card statement summary), F10 (notifications) and F05, F06, F20 (other
  statement kinds) are later features and are not required.

No item in this section is left as NEEDS CLARIFICATION; decisions are recorded in research.md (R1–R20).
The unknowns that need real artefacts, namely the eight reference formats, the MCP authorisation flow
against the owner's assistant, and Gmail's token lifetime for a personal project, are handled as early
spikes with decided fallbacks (R18), not left open.

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001–FR-004 intake, vault, matching, passwords | R2, R3, R8, R10; `Import`, `ExtractedStatement` |
| FR-005–FR-009 eight parsers, versions, mapping, "never post on a partial reading" | R4, R5; `BuiltinReader`, `Reader` (`mapping`) |
| FR-009a–FR-009g deterministic readers, connector, acceptance rule, AI reading | R5, R9, R16; `ReaderVersion`, `AssistantGrant`, `AiReadingSetting` |
| FR-010–FR-013 gate, review, corrections | R6, R12; `ExtractedStatement` gate fields, `ExtractionCorrection`, `ReviewItem` |
| FR-014–FR-018 duplicates | R11; `ExtractedLine.dup_status`, `LineMatch` |
| FR-019–FR-023 posting, locked periods, auto-post, undo | R13; `AccountImportSetting` |
| FR-024–FR-026 UPI | R7; `ExtractedLine.upi` |
| FR-027–FR-030 email, alerts | R10, R14; `MailboxConnection`, `MailMessage`, alert imports |
| FR-031–FR-034 review queue, overview, progress, audit | R12, R15; `/imports/review-queue`, `/imports/overview` |
| FR-035–FR-037 privacy, masking, tenancy | R8, R9, R17; RLS on every table |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F03 complies | Result |
|---|---|---|
| I. Single source of truth | Ingestion stores no financial fact: staged lines are evidence being read, and a posted entry lives only in the ledger (data-model preamble). Unknown values stay unknown: an unread balance or date is null, shown as Unknown, and forces review. Coverage gaps are the F02 coverage map, linked from the month overview (R15). | Pass |
| II. Facts accurate and provable | Posting goes through the ledger application layer and its posting templates, with status `Verified` for statement lines and `Inferred` for alerts, each entry linked to its document and location (R13). The gate is exact to the paisa with no override (R6). No transaction is invented: alerts are Inferred and later confirmed or flagged (R14). Duplicates are never double counted (R11). Corrections are audited and never edit posted entries; undo is by reversal (R13). | Pass |
| III. Evidence-first ingestion | The original is stored and fingerprinted by the vault before any reading; extraction runs after (R2). The verification gate sits before posting; a failure posts nothing and goes to review (R6). Duplicate documents, overlapping periods and duplicate transactions are detected (R11). Email access is explicit, read-only and scoped (R10). Password-protected PDFs are opened through the vault's saved passwords (R10). | Pass |
| IV. Categorise everything | Imported lines post as Uncategorised and appear in the F04 review queue, never hidden in totals. Categorisation itself is F04. | Pass (scope) |
| V. Works, easy to use | Auto-post with "posted today" and undo; one screen for each review reason; side-by-side correction; month overview; progress and in-app notification. Atomic posting, no partial data (SC-003). The SC-002 5-minute target is measured in a scripted month. Failures are visible: mailbox needs reconnect, reader needs fix, discrepancies (R10, R5, R14). | Pass |
| VI. Guidance never acts | Manual-entry matches are proposals the owner confirms. AI reading output always goes to review. The assistant connector cannot post, delete or read the ledger. Nothing initiates a payment or trade. | Pass |
| VII. Modular monolith | New leaf `pfm.ingestion` with four layers; it imports only other modules' `application` layers; nothing imports it. Domain code (engine, gate, matching, trimming, UPI, redaction) is plain Python; Celery tasks, views and the MCP adapter are thin adapters. import-linter contracts are extended (below). Each accounting event keeps its one posting template in the ledger. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI, reusing F01's Money, Problem, Cursor and Idempotency-Key. The reader language and the connector tools are contracts too. The frontend uses the generated client only; the MCP adapter calls the public API. | Pass |
| IX. Test-proven correctness | Test-first for the gate, matching, trimming and engine. Hypothesis properties: the gate rejects any single altered amount; no one-to-one matching assigns an entry twice; overlapping imports post the union exactly once; identical same-day lines never merge; engine output is deterministic; adversarial patterns stay within the time limit. Golden-file tests for the eight readers. Real PostgreSQL, fake and GreenMail mailboxes, contract, isolation and boundary tests. 100% line and branch coverage (R18). | Pass |
| X. Security and privacy | Account numbers never stored or logged, only `last4` and a keyed index (R8). Mailbox credentials and the AI key wrapped and never returned; OAuth tokens hashed; main passwords never accepted (R10, R17). Server-side scope so out-of-scope mail is never read (R10). Alert sender authentication (R14). Connector with least-privilege scopes, redaction and audit (R9). No external service sees statement content except the owner-authorised assistant and optional own-key AI. Audit on every import action. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; per-tenant readers, mailboxes, grants and settings; built-in readers and narration rules are shared, versioned reference data. | Pass |
| XII. UI and brand consistency | Screens compose design-system inventory components. One new component, `ReviewSplitView`, with a written reason and every state (R19). Status shown by icon and word. Playwright runs axe in light and dark mode. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` for every staged amount; `Decimal` only, constructed from strings; no float in any parser path (lint rule extends to `ingestion`). Rounding never occurs: amounts are read exactly as printed. | Pass |
| Technology stack | Mandated stack only. The new libraries are additions, each justified in R20; the MCP adapter is a separate small service, not a change of stack. | Pass |

**Gate result**: Pass. Two items are recorded in Complexity Tracking.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A malicious or malformed statement (parser crash, huge file, decompression bomb) | Vault limits and scanning first (F09); reading only through pdfium, `openpyxl`, `xlrd` and the standard library in the worker; per-statement time and memory limits; no network in the read path |
| A malicious or mistaken reader (ReDoS, huge definition, code execution) | Readers are data validated by a JSON Schema; RE2 linear-time patterns only; definition and pattern limits; no hooks for household readers; saved only if every sample passes the gate exactly and reads identically twice |
| Prompt injection through statement text into the owner's assistant | The connector can do almost nothing: no ledger, no posting, no deletion; only statements awaiting a reader are visible; the worst a hostile reader can do is fail the gate |
| Statement content or identifiers leaking to the assistant | Explicit owner grant with a plain-language consent page; server-side redaction (`standard` or `strict`); scope and import limits; every call audited; instant revocation |
| Theft or abuse of connector tokens | Short-lived tokens, hashed at rest, per-grant rate limit, scope checks on every call, revocation list |
| Reading mail outside the owner's scope | Scope compiled into a provider-side query; messages outside it are never listed or downloaded; a second client-side sender check; a test with a fake provider records exactly which messages were fetched (SC-007) |
| Mailbox credential theft | OAuth refresh tokens and app passwords wrapped with the vault key service, never serialised; disconnect erases them and revokes at the provider; read-only scopes only |
| Forged alert emails creating fake spending | Sender authentication verdict required, exact sender allowlist, entries marked Inferred and flagged if the statement does not confirm them |
| A wrong line posted as fact | The gate; scanned and AI-read statements always reviewed; corrections audited; undo by reversal; nothing merged silently |
| Duplicate or partial posting after a crash or retry | Single posting transaction; idempotent, state-checked stages with row locks; unique constraints per document and per entry |
| Account numbers or holder data in logs, responses or the database | Number kept in memory and reduced to `last4` plus a keyed index; log allow-list; contract test scans every response schema; holder name shown only for owner checking |
| AI provider key misuse (optional feature) | Off by default; wrapped, never displayed; used only for unknown formats; redacted input; every use logged; results always reviewed |
| Cross-household access | Fail-closed tenant managers, RLS, isolation tests on every endpoint, collector and connector tool (SC-010) |
| Residual risk: holder names and narrations are readable text in staging tables | Accepted: they are needed to show the owner what was read; protected by RLS, the same disk and backup protection as the ledger, and retained only with the import |

## Project Structure

### Documentation (this feature)

```text
specs/004-statement-ingestion/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R20
├── data-model.md        # Phase 1: tables, rules, state transitions, cross-module effects
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml             # /api/v1 ingestion contract (reuses F01 components)
│   ├── reader-spec.schema.json  # the reader definition language
│   └── assistant-connector.md   # the MCP connector: scopes, tools, guarantees
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── ledger/application/
│   └── ingestion_port.py            # NEW: post statement lines, confirm entry, reverse an import, candidate entries, lock check
├── accounts/application/
│   └── ingestion_support.py         # NEW: statement for a trimmed period, account matching helpers, bulk clearing
├── documents/application/           # F09 additions: layout(document), passwords.try_unlock, details by ingestion
└── ingestion/                       # NEW module (a leaf)
    ├── domain/
    │   ├── layout.py                # words to lines, columns, locations (pure Python)
    │   ├── engine.py                # reader interpreter: detect, fields, table, conventions
    │   ├── reader_schema.py         # validation, limits, canonical form and hash
    │   ├── gate.py                  # chain, totals and card totals, exact decimals
    │   ├── upi.py                   # narration rules to payee, VPA, reference, direction, bank
    │   ├── duplicates.py            # signatures, overlap trimming, occurrence-index matching
    │   ├── matching.py              # one-to-one assignment of lines to existing entries
    │   ├── alerts.py                # alert fingerprints and reconciliation rules
    │   ├── redaction.py             # identifier masking for the connector and AI reading
    │   └── review.py                # review reasons and their actions
    ├── application/
    │   ├── intake.py, pipeline.py   # stages, state machine, locks
    │   ├── reading.py, accounts.py  # reader selection, account matching and creation
    │   ├── posting.py, undo.py      # the single posting transaction; reversal
    │   ├── review.py, corrections.py
    │   ├── duplicates.py, mappings.py
    │   ├── overview.py              # month overview, posted today
    │   ├── readers.py               # household readers, versions, acceptance rule
    │   ├── mailboxes.py, collection.py, alerts.py
    │   ├── assistant.py             # grants, scoped tools, redacted layout, audit
    │   └── ai_reading.py            # optional own-key reading
    ├── infrastructure/
    │   ├── models.py, migrations/   # tables, constraints, RLS
    │   ├── reference/readers/       # built-in readers (JSON), narration rules, dataset_version
    │   ├── mail/                    # MailboxClient port; gmail.py, graph.py, imap.py
    │   ├── oauth.py                 # django-oauth-toolkit wiring and dynamic client registration
    │   ├── ai/                      # AiReader port; anthropic.py, openai_compatible.py
    │   ├── tasks.py                 # Celery: read, post, collect (every 15 minutes), re-run
    │   └── management/commands/     # load_f03_fixtures, ingestion_reader_benchmark
    ├── api/                         # DRF views, serializers, URL routes; /assistant/* endpoints
    └── mcp_server.py                # the MCP adapter (separate process; calls the REST API only)

backend/tests/
├── unit/ingestion/                  # domain with fakes
├── property/ingestion/              # gate, matching, trimming, determinism, UPI, regex safety
├── integration/ingestion/           # PostgreSQL pipeline, posting atomicity, mail adapters, GreenMail
├── contract/                        # schemathesis against contracts/openapi.yaml; reader-schema and MCP tool checks
├── isolation/                       # every endpoint, collector and tool, across households and members
└── acceptance/ingestion/            # goldens for the eight formats; SC-001 to SC-010 on the representative month

frontend/src/
├── app/imports/                     # overview, review queue, posted today, upload; [id] review screen; mapping
├── app/settings/mailboxes/, readers/, assistant/, ai-reading/
└── components/imports/              # ReviewSplitView, ImportStatusBadge, ReviewReasonCard, ColumnMapper, GateResultPanel, ConnectorConsent

tests/fixtures/anonymised/f03/       # reference statements and golden JSON for the eight formats; synthetic variants
tests/fixtures/anonymised/check_no_real_data.py
docker-compose.yml                   # + assistant-mcp service; CI: greenmail
```

**Structure Decision**: The F01 web-application layout, with one new backend leaf module `ingestion`, as
the constitution's module list and `docs/architecture.md` name it. The MCP adapter lives beside it as a
separate process so the WSGI API stays free of protocol concerns, and calls only the public API.

## Changes to other modules and docs (for `/speckit-tasks`)

1. **F01 ledger**: add `ledger.application.ingestion_port` (post statement lines in one transaction with
   `source_type = document`, status `Verified` or `Inferred`; confirm an existing entry as `Verified`;
   reverse an import's entries; find unclaimed candidate entries; check locked periods; resolve the
   Uncategorised counter-account). A batched path is added only if the first performance task shows the
   per-entry cost is too high (R13).
2. **F02 accounts**: add `accounts.application.ingestion_support` (create a statement for a trimmed
   period with `source = import`; find accounts by blind index or by institution plus last four; prefill
   account creation from a statement; bulk cleared marks).
3. **F09 documents**: add `layout(document)` (words with boxes and confidence from the text layer or OCR),
   `passwords.try_unlock(document, issuer_hint, doc_type)`, and an overlay prop on `DocumentViewer`;
   allow `source` values `email` and `ingestion`.
4. **common**: add the `ImportPosted`, `ImportNeedsReview`, `ImportFailed`, `MailboxNeedsReconnect` and
   `AlertDiscrepancyRaised` events (F10 subscribes later).
5. **import-linter** (`.importlinter`): add `pfm.ingestion` to the layers and domain-pure contracts; allow
   it to import only the `application` layers of ledger, accounts, documents, audit and identity; forbid
   every other module from importing `pfm.ingestion` (leaf contract).
6. **design-system (022)**: add `ReviewSplitView` with every state to `design-system/components.md`.
7. **Infrastructure and docs**: `assistant-mcp` service in Docker Compose; GreenMail and the fixture
   anonymisation check in CI; `.env.example` names; reader-authoring guide for the owner's assistant in
   `docs/`; update `docs/architecture.md` and the requirements register and feature catalogue.
8. **Specs**: record in `specs/002-account-management/` that F02 trimmed statements and `source = import`
   are now used; record in `specs/003-document-vault/` the three F09 additions above.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: every tenant table has `tenant_id` and RLS; no table stores a balance or a posted
  fact; the full account number is never a column (only `last4` and a keyed index); mailbox credentials
  and the AI key are ciphertext; built-in readers are shared reference data; money is `NUMERIC(19,4)`.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on every creating POST
  except the fingerprint-idempotent upload; cursor pagination; problem details; no response field carries
  a credential, token, key or account number (only `account_last4`); mailbox and AI secrets are
  `writeOnly`; the connector endpoints are scoped and separate from the UI's.
- **contracts/reader-spec.schema.json**: data only, no code; RE2 patterns; size and count limits;
  `hooks` is reserved for built-ins and rejected for household readers.
- **contracts/assistant-connector.md**: least-privilege scopes, redaction, audit and revocation stated.
- **quickstart.md**: covers the non-negotiable scenarios: the gate and all-or-nothing posting, duplicate
  and overlap handling, the eight goldens, scoped mail collection, alerts, mappings, UPI, the assistant
  flow with zero AI calls in routine reads, the month overview and the 5-minute target, and isolation.

Result: **Pass**, with the two recorded complexity items below.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| A separate `assistant-mcp` process, an OAuth authorisation server and a reader-definition language, instead of ordinary per-bank parser code | The spec (FR-009a to FR-009f, clarification Q3) requires that new formats be created and fixed by the owner's own assistant through a standard tool interface, with readers that are deterministic, non-executable and household-scoped | A Python class per bank cannot be created by an assistant without running its code (forbidden by FR-009a). Building the eight built-ins on the same engine avoids a second parsing mechanism, so the language is paid for once |
| A batched ledger posting path (only if the performance task requires it) | SC-009 requires 500 lines in under 1 minute; F01's per-entry cost is unmeasured for bulk | Calling the existing per-entry service is simpler and is used unless measurement shows it is too slow (R13). The batch path would be added to the ledger port, with the same posting rules and constraints |

## Implementation notes (2 Dec 2026)

Decisions made while building the essentials. Each follows the plan's stated default unless noted.

- **Public interface for later features.** Features 005 to 021 were specified against F03 before this
  plan existed, so `pfm.ingestion.application` exposes what they assumed: `kinds.register(kind)` and
  `kinds.register_statement_kind(kind, reader_set, gate, posting_adapter)` (loans, investments, tax),
  `facts.line_facts(entry_ids)` (categorisation), `card_summary.register(check_summary,
  record_statement)` (credit cards, called in the posting transaction), `readings.read_document(
  document_id, kind_key)` and `readings.register_builtin(definition)` (assets, insurance, property, tax,
  credit; suggestions only), and `routes.register_mail_route(sender, handler)` (credit reports, bills).
  The reader language gained `statement_type: document` with a `document_kind` and no transaction
  table, so those modules can ship readers on the same engine (contract and schema updated).
- **Owner decision 2 Dec 2026: accept plan default** for R13: entries are posted one by one through the
  ledger's normal posting service inside a single transaction. No batched path was added; SC-009 is
  measured in T066.
- **Connector authorisation.** The fallback in `assistant-connector.md` is built: a revocable bearer
  grant (scopes, redaction, expiry, hashed at rest, household id inside the token, audit channel
  `assistant`, 60 calls a minute). The OAuth 2.1 authorisation server with dynamic client registration
  and the per-caller token passthrough in the MCP adapter wait for the authorisation spike (T067).
- **Mailbox consent.** Connection takes an app password (IMAP) or a read-only refresh token that is
  already issued; the browser consent redirect for Gmail and Microsoft is part of T067.
- **Built-in readers** are written for synthetic reference layouts. They are replaced by readers built
  from the owner's anonymised statements before SC-001 is claimed (T040).
- **Spreadsheets** with a running-balance column get their opening balance from the first line and
  their closing balance from the last; sheets with none ask the owner to declare both.
- **Alert readers** exist for one synthetic format; real alert formats need the owner's samples.

## Amendment from F06 (Investment Portfolio)

F06 registers its statement kinds with `pfm.ingestion.application.kinds.register_statement_kind(kind,
reader_set, gate, posting_adapter)`; `Extraction` and `GateResult` are imported from that module
(F03 re-exports `Extraction` explicitly). The kinds are `cas_mf`, `cas_demat`, `epf_passbook`,
`nps_statement`, `broker_tradebook` and `broker_holdings`. The gate is pluggable per kind and posting
runs only after it passes (see `specs/009-investment-portfolio/contracts/ingestion-port.md`).
