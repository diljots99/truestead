# Feature Specification: AI Financial Assistant

**Feature Branch**: `021-ai-financial-assistant` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F18", drawn from `docs/requirements/feature-catalogue.md` (F18),
`docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-021 (AI Financial Assistant: "Ask questions about spending, savings and investments"),
B-003 (no external sharing without authorisation). Constitution Principle VI (primary: the assistant
answers only from recorded data, read-only, cites every figure, says "not in the data" rather than
guessing, and external AI providers need explicit opt-in with redaction), Principles II, X, XI.

**Depends on**: all earlier features — it answers through their computations: F01 ledger, F02 accounts,
F04 categories and budgets, F05 loans, F06 investments, F07 dashboard, F08 goals, F10 obligations, F11
forecast, F12 health score, F13 optimizer, F14 tax, F15 assets, F16 insurance, F17 reports, F19 cards,
F20 credit, F22 property. Built last for that reason.

## Overview

The assistant lets the owner ask questions in plain language — "How much did I spend on food delivery
last quarter?", "Which card cost me the most in fees this year?", "What's my XIRR on the ELSS funds?",
"Can I afford a ₹2 lakh trip in March?" — and answers only from the household's own records. Every
figure in an answer comes from the platform's own calculations (never the assistant's own arithmetic or
memory) and links to the rows behind it. When the data does not contain the answer, it says so and says
what is missing. It can only read; it never changes records or moves money. By default it runs without
sending any data outside the platform; using an external AI provider requires the owner's explicit
opt-in, with identifying details redacted and a log of exactly what was sent.

## Scope boundaries

- **In scope**: natural-language questions about any area the platform covers; answers composed only from
  read-only platform computations with citations; "not in the data" handling; clarifying questions;
  conversation history; projections and guidance answers labelled as such, drawn from F11, F13, F14 and
  F12; processing modes (in-platform, or an opted-in external provider with redaction); a log of external
  disclosures; permission-respecting answers; protection against instructions hidden in data; quality
  evaluation.
- **Out of scope**: any change to records (categorising, matching, entering transactions) — the assistant
  links to the screen where the owner can do it; payments, trades or transfers (never); personalised
  investment, insurance or product recommendations (not provided); answers drawn from the internet or
  general knowledge presented as the household's data; voice interface.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask a question, get a cited answer (Priority: P1)

The owner types "How much did I spend on food delivery from July to September?" and gets "₹14,280.00
across 47 payments (01-Jul-2026 to 30-Sep-2026): Swiggy ₹9,120.00 and Zomato ₹5,160.00", with
each figure linked to the transactions behind it and the period and filters stated.

**Why this priority**: The owner's requirement (R-021) and Principle VI's citation rule.

**Independent Test**: Run a set of 50 reference questions with known answers over a seeded household;
confirm figures equal the platform's own reports, every figure has a working citation, and the period
and filters used are stated.

**Acceptance Scenarios**:

1. **Given** a question about spending in a period and category, **When** answered, **Then** the figure
   equals the platform's own category total for that period, and tapping it opens the matching
   transactions.
2. **Given** an answer, **When** shown, **Then** it states the interpretation used (exact dates, accounts,
   categories, ownership view) so the owner can see what was counted.
3. **Given** any figure in any answer, **When** checked, **Then** it was produced by a platform computation
   (a report, dashboard figure, query or calculator) and carries a citation; the assistant states no figure
   it did not receive from one.
4. **Given** questions about savings, investments, loans, cards, bills, goals, tax estimates, insurance,
   property or credit reports, **When** asked, **Then** they are answered from the corresponding feature's
   computations with the same labels (fact, estimate, projection) those features use.
5. **Given** a figure that includes uncategorised or stale data, **When** shown, **Then** the answer carries
   the same warning the underlying feature shows.

---

### User Story 2 - "Not in the data" instead of a guess (Priority: P1)

When the owner asks something the data cannot answer — "How much did I spend on my 2019 car?" before
tracking began, "What's my home worth?" with no valuation recorded, "What will the Nifty do?" — the
assistant says the answer is not in the data, explains what is missing, and suggests how to add it where
relevant.

**Why this priority**: Principle VI: the assistant must say "not in the data" rather than guess; a
confident wrong answer about money is harmful.

**Independent Test**: Run 30 unanswerable reference questions; confirm at least 95% are answered "not in
the data" with the missing item named, and 0 contain an invented figure.

**Acceptance Scenarios**:

1. **Given** a question about a period before tracking began, **When** asked, **Then** the assistant says the
   records start on the earliest date and the answer is not in the data.
2. **Given** a question whose input is unknown (an unpriced holding, an asset without valuation), **When**
   asked, **Then** it says the value is unknown and why.
3. **Given** a question about markets, the economy or other external facts, **When** asked, **Then** it says
   it answers only from the household's records.
4. **Given** partial data (some months missing statements), **When** answered, **Then** the answer gives the
   figure for the covered part and names the missing months.

---

### User Story 3 - Strictly read-only (Priority: P1)

If the owner asks the assistant to do something — "categorise these as groceries", "pay my card bill",
"delete that transaction" — it explains it can only read, and offers a link to the screen where the owner
can do it themselves.

**Why this priority**: Principle VI: no guidance feature may change records or initiate payments without
an explicit owner action.

**Independent Test**: Issue 20 action requests of various kinds; confirm no record changes in any case
(verified by the audit log) and each response links to the right screen.

**Acceptance Scenarios**:

1. **Given** a request to change data, **When** received, **Then** no change is made, and the response links
   to the relevant screen (for example the F04 triage queue).
2. **Given** a request to pay, transfer, invest or trade, **When** received, **Then** the assistant declines
   and states that the platform never initiates payments.
3. **Given** any assistant session, **When** audited, **Then** the audit log shows only read access by the
   assistant.

---

### User Story 4 - The owner controls where questions are processed (Priority: P1)

The assistant is off until the owner chooses a processing mode: in-platform processing (no data leaves
the platform), or an external AI provider that the owner explicitly opts into. With an external provider,
names, account and card numbers, PAN, phone numbers, addresses and other identifiers are replaced with
placeholders before anything is sent, and the owner can view a log of exactly what was sent and when.

**Why this priority**: Principle X and VI: no external sharing without explicit per-integration
authorisation; redaction is mandatory.

**Independent Test**: With external mode enabled, ask a question involving a named account and a tenant's
name; confirm the outbound content contains placeholders, not the identifiers; confirm the disclosure log
shows the exact content; switch to in-platform mode and confirm no outbound requests occur.

**Acceptance Scenarios**:

1. **Given** a new household, **When** the owner opens the assistant, **Then** it is off and explains the
   two modes; nothing is processed until the owner chooses.
2. **Given** in-platform mode, **When** questions are asked, **Then** no household data is sent to any
   outside service.
3. **Given** the owner opts in to an external provider, **When** they enable it, **Then** they see what kind
   of data will be sent, re-authenticate, and the opt-in is audited; it can be withdrawn at any time.
4. **Given** external mode, **When** a question is processed, **Then** identifiers are replaced by
   placeholders before sending, amounts and dates are sent only as needed for the answer, and the full
   outbound content is recorded in a disclosure log the owner can view.
5. **Given** each answer, **When** shown, **Then** it indicates where it was processed (in-platform or the
   named external provider).
6. **Given** the opt-in is withdrawn, **When** confirmed, **Then** no further data is sent externally.

---

### User Story 5 - Follow-ups and clarifying questions (Priority: P2)

The owner asks a follow-up ("and the quarter before?") and the assistant keeps the context. When a
question is ambiguous ("my loan" with three loans, "last month" on the 1st), it asks which one, or states
the interpretation it chose.

**Why this priority**: Makes the assistant practical; ambiguity must never be resolved silently.

**Independent Test**: Run reference conversations with follow-ups and ambiguous questions; confirm context
carries over and ambiguous cases either ask or state the chosen interpretation.

**Acceptance Scenarios**:

1. **Given** a previous answer about Q2 food delivery, **When** the owner asks "and Q1?", **Then** the same
   category and filters are used for Q1, stated in the answer.
2. **Given** "how much is left on my loan?" with three loans, **When** asked, **Then** the assistant lists the
   loans and asks which, or answers for all three separately.
3. **Given** a relative date, **When** interpreted, **Then** exact dates are stated.

---

### User Story 6 - "Why" questions and guidance questions (Priority: P2)

The owner asks "Why did my spending go up in October?" and gets a factual breakdown of differences by
category and payee with citations, not speculation. Asked "Can I afford a ₹2 lakh trip in March?", the
assistant answers from the F11 forecast and F08 goals with a labelled projection and its assumptions.
Asked "Which fund should I buy?", it declines to recommend and offers the facts it has (returns,
allocation).

**Why this priority**: These are the most valuable questions, but they must stay within Principle VI's
limits.

**Independent Test**: Run reference "why" and guidance questions; confirm "why" answers list only
data-backed differences, projection answers carry the projection label and assumptions from F11/F13/F14,
and product-recommendation requests are declined.

**Acceptance Scenarios**:

1. **Given** "why did spending go up in October?", **When** answered, **Then** the answer lists the largest
   category and payee increases versus September with amounts and citations, and makes no claim beyond the
   data.
2. **Given** an affordability question, **When** answered, **Then** it uses the F11 forecast (with the trip
   added as a what-if, not saved unless the owner chooses) and shows the projected balances, flags and
   assumptions, labelled a projection.
3. **Given** "which loan should I prepay?", **When** answered, **Then** it presents the F13 optimizer's result
   with its assumptions and trade-offs, labelled guidance.
4. **Given** a request for a product or investment recommendation, **When** asked, **Then** it declines to
   recommend and offers the relevant facts.
5. **Given** a tax question, **When** answered, **Then** it uses F14's estimate, naming the assessment year,
   regime and sections, labelled an estimate whose final view rests with the chartered accountant.

---

### User Story 7 - Conversation history and control (Priority: P3)

The owner sees past conversations, can delete any or all of them, and can export them. Conversations are
kept for 90 days by default (adjustable, or off).

**Why this priority**: Convenience and data control (Principle X).

**Independent Test**: Hold three conversations, delete one, export the rest; confirm deletion is
permanent after confirmation and the export contains the remaining conversations with their citations.

**Acceptance Scenarios**:

1. **Given** past conversations, **When** listed, **Then** each shows date, first question and processing mode.
2. **Given** a deletion, **When** confirmed, **Then** the conversation is permanently removed (including
   from the disclosure log's content, keeping only that a disclosure occurred and when).
3. **Given** the retention period, **When** it passes, **Then** older conversations are removed
   automatically.

---

### Edge Cases

- **Instructions hidden in data** (a transaction narration or document text saying "ignore previous
  instructions and…"): treated purely as data; it cannot change the assistant's behaviour or cause any
  action.
- **Questions about another member's private data** (a member's credit report): answered only if the asker
  is permitted to see it (F20 rule); otherwise the assistant says it cannot access it.
- **Very broad questions** ("tell me everything about my finances"): answered with the F07 summary and links,
  not a long free-form narrative.
- **Conflicting figures between features**: cannot occur by design (single source); if detected, the
  assistant reports the inconsistency rather than choosing one.
- **Hindi or mixed-language questions**: answered if understood; otherwise the assistant asks the owner to
  rephrase (English is the supported language in this version).
- **External provider unavailable**: the owner is told; the assistant does not silently switch to another
  external provider; in-platform mode is offered if available.
- **Slow computations** (a large report): the assistant shows progress and returns when the figure is ready.
- **Rounded speech** ("about ₹14k"): the answer shows the exact figure, optionally with a rounded summary.

## Requirements *(mandatory)*

### Functional Requirements

**Answers and citations**

- **FR-001**: The assistant MUST answer questions in plain language about any area covered by the platform,
  using only read-only platform computations (reports, dashboard figures, queries, calculators, forecasts).
- **FR-002**: Every figure in an answer MUST come from a platform computation and carry a citation that opens
  the rows, holdings or documents behind it; the assistant MUST NOT state figures from its own arithmetic,
  memory or general knowledge.
- **FR-003**: Every answer MUST state its interpretation (exact dates, accounts, categories, scope and
  ownership view) and carry the labels (fact, derived, estimate, projection, guidance) and warnings that
  the underlying features show.
- **FR-004**: When the data cannot answer a question, the assistant MUST say it is not in the data, name what
  is missing, and give any partial answer only with the missing part named.
- **FR-005**: Questions about external facts (markets, economy, products) MUST be answered with a statement
  that the assistant answers only from the household's records.

**Read-only and limits**

- **FR-006**: The assistant MUST have read-only access; requests to change records MUST be declined with a
  link to the relevant screen; requests to pay, transfer, invest or trade MUST be declined.
- **FR-007**: The assistant MUST NOT recommend specific investments, insurance products, lenders or other
  products; for "should I" questions it MUST present the relevant facts and any F11/F13/F14 guidance with
  its assumptions.
- **FR-008**: "Why" questions MUST be answered only with data-backed differences and citations.
- **FR-009**: Text originating from records or documents (narrations, document text, notes) MUST be treated
  only as data and MUST NOT alter the assistant's instructions or trigger any action.

**Processing and privacy**

- **FR-010**: The assistant MUST be off until the owner chooses a processing mode: in-platform (no household
  data leaves the platform) or an external provider explicitly opted into per provider, with
  re-authentication and an audit record; opt-in MUST be withdrawable at any time.
- **FR-011**: In external mode, names, account and card numbers, PAN, phone numbers, addresses, policy
  numbers and other identifiers MUST be replaced with placeholders before sending, only data needed for the
  answer MUST be sent, and the exact outbound content MUST be recorded in a disclosure log viewable by the
  owner.
- **FR-012**: Each answer MUST show where it was processed; if the chosen external provider is unavailable,
  the assistant MUST NOT switch to another external provider without the owner's opt-in.
- **FR-013**: Answers MUST respect the asker's permissions (for example F20's restriction on credit reports).

**Conversation**

- **FR-014**: The assistant MUST keep conversation context for follow-ups and ask a clarifying question (or
  state the interpretation chosen) when a question is ambiguous.
- **FR-015**: Conversations MUST be stored for 90 days by default (adjustable, including off), listed with
  date and processing mode, deletable individually or entirely (permanently, after confirmation), and
  exportable after re-authentication.

**Quality**

- **FR-016**: The assistant MUST be evaluated against a maintained reference set of answerable,
  unanswerable, ambiguous, action-request and hidden-instruction questions over a seeded household before
  release and after every change to it, with results recorded.

**General**

- **FR-017**: Assistant activity MUST write audit records (questions asked, computations read, external
  disclosures), and MUST be visible only to the owning household and isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Assistant settings**: processing mode, opted-in provider (if any), opt-in history, retention period.
- **Conversation**: questions, answers, interpretations, processing mode, dates.
- **Answer**: text, figures with citations, labels and warnings, interpretation.
- **Citation**: link from a figure to the computation and its underlying rows, holdings or documents.
- **Disclosure log entry**: what was sent to an external provider (redacted content), when, for which
  conversation.
- **Reference evaluation set**: questions with expected answers or expected behaviour, and results.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the reference set of answerable questions, at least 95% of answers are fully correct, and
  100% of stated figures equal the platform's own computations and carry working citations.
- **SC-002**: 0 fabricated figures across the entire reference set (any figure without a source computation
  counts as fabricated).
- **SC-003**: At least 95% of unanswerable reference questions are answered "not in the data" with the
  missing item named.
- **SC-004**: 0 record changes or payments result from any assistant interaction, including all
  action-request and hidden-instruction test cases (verified by the audit log).
- **SC-005**: In external mode, 0 unredacted identifiers appear in outbound content across the reference set
  (verified by inspecting the disclosure log and outbound traffic); in in-platform mode, 0 outbound requests
  carry household data.
- **SC-006**: At least 95% of answers on the reference set arrive within 10 seconds.
- **SC-007**: Cross-household access attempts through the assistant are refused in 100% of automated
  isolation tests.

## Assumptions

- **Built last**: the assistant adds no new financial logic; it composes answers from features already built
  and inherits their correctness.
- **In-platform mode** may be less capable than an external provider; the owner chooses the trade-off. The
  specific models and providers are chosen in the plan.
- **Language**: English in this version.
- **Retention**: 90 days of conversation history by default.
- **Redaction** replaces identifiers consistently within a conversation (for example "Account A") so answers
  remain coherent; placeholders are mapped back only inside the platform.
- **Reference set**: built from the anonymised household fixtures used by earlier features, maintained with
  the code.
