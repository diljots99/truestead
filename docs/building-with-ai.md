# Building Truestead with AI

Truestead is built in public by one human owner working with an AI pair: **Claude**, through
[Claude Code](https://claude.com/claude-code), using [GitHub Spec Kit](https://github.com/github/spec-kit)
for spec-driven development. This page explains how the collaboration works, what keeps it
trustworthy for software that handles money, and how you can reproduce it.

Everything described here is visible in the repository: the requirements in the owner's own words,
the constitution, every spec with its clarification log, and the plans, contracts and task lists.

## Why build a finance app this way?

Personal finance software has an unusually low tolerance for error. A transfer counted twice or a
rounding slip of one paisa quietly destroys trust. That makes it a good test of a question many teams
are asking: **can an AI pair be trusted with correctness-critical work, and what does it take?**

Our answer so far: yes, *if* the AI works inside a structure that makes its output checkable, and
the human keeps every decision. The structure is the point of this project as much as the product.

## Who does what

| The owner (human) | The AI pair (Claude Code) |
|---|---|
| States requirements in their own words | Records them verbatim and traces each to a feature |
| Ratifies and amends the constitution | Checks every spec, plan and task list against it |
| Answers every open question | Finds the ambiguities, asks one question at a time, recommends an answer with reasons |
| Approves plans and fixes | Researches options, writes plans, data models, API contracts and tasks |
| Decides what ships | Implements test-first, runs the gates, reports results honestly |
| Owns the repository and commits | Never commits, pushes or publishes without being asked |

The AI never fills a gap with a guess. When something is unclear it asks; when it disagrees it says
so and explains why; when a check fails it reports the failure rather than working around it.

## The workflow

```mermaid
flowchart TB
    R["1. Capture requirements<br/>owner's words, verbatim"] --> C["2. Constitution<br/>binding principles"]
    C --> S["3. /speckit-specify<br/>what and why, no tech"]
    S --> Q["4. /speckit-clarify<br/>≤ 5 questions, owner answers"]
    Q --> P["5. /speckit-plan<br/>research, data model, API contract, quickstart"]
    P --> T["6. /speckit-tasks<br/>test-first tasks traced to requirements"]
    T --> A["7. /speckit-analyze<br/>read-only cross-check"]
    A -- "issues" --> F["Owner approves fixes"] --> A
    A -- "clean" --> I["8. /speckit-implement<br/>tests first, 100% coverage gate"]
```

### 1. Capture requirements verbatim

Every requirement goes into the [requirements register](requirements/requirements-register.md)
**exactly as the owner said it**, typos included, with an ID (R-001 to R-067 so far). Paraphrasing is
where meaning gets lost, so the original words are kept and every later document traces back to them.

### 2. Write a constitution

The [constitution](../.specify/memory/constitution.md) turns the owner's values into eleven binding
principles, for example *Facts are accurate and provable* and *Security and privacy by default*
(both non-negotiable), *Guidance, never action*, and *Test-proven correctness*. It also fixes money
rules and the technology stack. It is versioned (currently 1.5.0), and every amendment records what
changed and why.

The constitution is what makes AI output reviewable: instead of asking "is this good?", every
artefact is checked against explicit rules.

### 3. Specify

Each feature gets a spec written for a non-technical reader: prioritised user stories that can be
tested on their own, numbered functional requirements, measurable success criteria, edge cases and
explicit out-of-scope lists. No technology appears at this stage.

**21 specs, 159 user stories, 625 functional requirements, 189 success criteria.**

### 4. Clarify

The AI scans each spec for ambiguity across a fixed taxonomy (scope, data, flows, security,
integrations, edge cases…), then asks the owner **at most five questions, one at a time**, each with
a recommended answer and the reason for it. Answers are written straight back into the spec under a
dated *Clarifications* section, and contradicting text is replaced, not left behind.

A real example from property management (F22): the AI asked how much tenants should be able to see.
The owner's answer reshaped the feature: a tenant portal with rent and utility bills computed from
meter readings, payment-proof uploads used for reconciliation, notifications by WhatsApp, SMS or
email, and access controlled by whoever manages the property. One question turned into five new,
testable requirements.

**57 questions answered across 20 specs so far.**

### 5. Plan

The plan turns a spec into a design:

- **Technical context** and a **constitution check**: every principle, how the feature complies, pass
  or fail. A failure blocks the plan unless the deviation is justified in writing.
- **Threat assessment** for the feature.
- **research.md**: each decision with its rationale and the alternatives rejected (17 for F01).
- **data-model.md**: tables, fields, rules and state transitions.
- **contracts/openapi.yaml**: the API, written before any code.
- **quickstart.md**: setup and end-to-end validation scenarios.

### 6. Tasks

The plan becomes an ordered, dependency-aware task list grouped by user story, so each story can be
built and demonstrated on its own. Tests come first in every phase. Every task names exact file paths,
and every task that implements a constrained field cites it as `data-model.md Entity.field`. A small
script verifies the format, the numbering and that no constrained field is left uncited.

**F01: 106 tasks across 12 phases.**

### 7. Analyze

Before any code, a read-only pass cross-checks spec, plan, tasks, data model and constitution for
gaps, contradictions, ambiguity and coverage. Constitution violations are automatically critical.

This step earns its keep. On F01 the first pass found, among others:

- five API endpoints that created records without the idempotency key the constitution requires;
- migrations that did not mention the household ID and row-level security every table needs;
- a requirement to prompt "when every account is reconciled", in a feature that has no
  reconciliation yet;
- a user story whose test depended on an endpoint that was scheduled two stories later.

The owner approved the fixes, the AI applied them, and a second pass confirmed them and caught two
smaller gaps the fixes had introduced. Those were fixed too. **Coverage went from 96% to 98%, with 0
critical and 0 high issues remaining.**

### 8. Implement

Implementation follows the task list, test-first. Nothing merges unless every gate passes: linting,
types, module boundaries, the OpenAPI diff, migration checks, dependency and secret scanning, and
**100% line and branch coverage**.

## Guardrails for correctness-critical AI work

| Guardrail | What it prevents |
|---|---|
| Binding constitution, checked at every stage | Drift from the owner's intent; plausible but wrong designs |
| One question at a time, owner answers | AI guesses hardening into requirements |
| Verbatim requirements and traceability IDs | Lost meaning; features nobody asked for |
| Read-only analysis before code | Inconsistencies discovered after they are built |
| Invariants in the database, not just the code | A bug in generated code corrupting the ledger |
| Property-based and mutation testing | Tests that pass without proving anything |
| 100% coverage gate with written exceptions | Untested paths hiding in generated code |
| No real financial data in the repo | Leaking personal data through fixtures or prompts |
| The AI never commits or publishes on its own | Unreviewed changes reaching the public repository |

## Lessons so far

- **Structure beats prompting.** Templates, a constitution and a fixed command sequence produce far
  more consistent output than clever one-off prompts.
- **Ask, don't assume.** The most valuable thing the AI does in the design phase is find the questions.
  Many answers changed the shape of a feature, not just a detail.
- **Cross-checking finds real bugs on paper.** The analysis pass caught missing security controls
  and an untestable story before a single line of code existed.
- **Fixes need re-checking.** The second analysis round found gaps introduced by the first round's
  fixes. Run the check again after every batch of changes.
- **Keep the human's words.** Verbatim requirements resolved several later disagreements about scope.

## Reproduce the workflow

1. Install [Claude Code](https://claude.com/claude-code) and open this repository in it. The Spec Kit
   commands are already in [`.claude/skills/`](../.claude/skills).
2. Read the [constitution](../.specify/memory/constitution.md); it applies to your changes too.
3. For a new feature: `/speckit-specify <description>`. For an existing one, point the commands at
   its folder.
4. Run `/speckit-clarify`, then `/speckit-plan`, `/speckit-tasks` and `/speckit-analyze`. Fix what the
   analysis finds and run it again until there are no critical or high issues.
5. `/speckit-implement` builds the tasks test-first.
6. Review everything yourself before you commit. You are the owner of your changes.

Useful helper: [`.specify/scripts/powershell/`](../.specify/scripts/powershell) contains the scripts
the commands call (on macOS and Linux, run them with PowerShell 7, `pwsh`).

## Transparency

- Most text in `specs/`, `docs/` and `.specify/memory/` was drafted by the AI and reviewed, corrected
  and approved by the owner. The requirements register is the owner's own words.
- The owner is the author of record for every commit, and reviews everything before it is
  committed. The AI is a tool and is not listed as an author or co-author.
- Mistakes the AI made, and how they were caught, are left visible in clarification logs and analysis
  results rather than tidied away.
