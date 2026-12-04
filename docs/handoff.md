# Handoff: where the project stands and how to continue

Written 2026-12-04, with `main` at the merge of PR 51. Read this first if you are an agent or a
person picking the work up. The per-feature table is in [roadmap.md](roadmap.md); deferred tasks are
in [pending-work.md](pending-work.md); the rules are in [CLAUDE.md](../CLAUDE.md) and the
[constitution](../.specify/memory/constitution.md) (v1.8.0).

## 1. Where the project stands

- **Specs, plans, tasks and analysis exist for all 22 features** (`specs/001` to `specs/022`). The
  owner answered the open planning questions on 2 Dec 2026; each plan records the decisions.
- **Features 001 to 013 are on `main`**: the essentials are built (backend, API and core screens)
  with the long tail deferred. Counts are ticked tasks over total in each `tasks.md`; see the table
  in [roadmap.md](roadmap.md). Highlights:
  - **001 Ledger core** 106/111 and **003 Document vault** 129/138, **004 Ingestion** 63/71,
    **005 Categorisation** 139/150, **006 Credit cards** 110/117, **007 Loans** 119/128,
    **008 Bills** 143/155, **009 Investments** 127/145, **010 Net worth** 85/97,
    **011 Reports** 72/98, **012 Forecast** 118/133, **013 Health score** 70/76.
  - **002 Accounts is only partly built (93/132).** Not built: cash counts (US6), account
    lifecycle (US7), foreign-currency rates from the ECB (US1 and US3), and the isolation,
    acceptance and polish tasks T119 to T132. Finish these before relying on multi-currency.
- **Features 014 to 022 are not on `main`.** 014 (goals, 96/116 ticked) and 015 (EMI optimizer,
  80/93 ticked) have draft PRs 53 and 54 (see section 2). 016 to 022 are not started.
- Test and coverage status: the session reports behind each PR claimed backend suites of about 2,800
  tests passing with 100% coverage on each new feature, and frontend suites of about 675 tests.
  **These were not independently re-run.** The repo-wide backend coverage was reported as 99% (below
  the 100% gate) and the frontend global coverage gate fails, because of gaps in older features'
  files. Closing those gaps is a pending task (section 2).

## 2. Work in flight (not merged)

At handoff **no agent session was running**: all three below had stopped (usage limit or a died
session) and their work is committed on branches with draft PRs. Tests and gates were **not** re-run
after the stop; do that before marking a PR ready. Worktrees live under `.claude/worktrees/`.

| Work | Branch | Draft PR | State |
|---|---|---|---|
| 014 Financial goals | `feat/014-financial-goals` (worktree `014-financial-goals-8b9817`) | 53 | 96 of 116 tasks ticked; checkpoint commit |
| 015 EMI optimizer | `feat/015-emi-optimizer` (worktree `015-emi-optimizer-aa08c0`) | 54 | 80 of 93 tasks ticked; checkpoint commit |
| Repo-wide coverage gaps (backend 99%, frontend gate) | `feat/012-cash-flow-forecast` (worktree `012-cash-flow-forecast-0ba240`) | 55 | Tests only; incomplete |
| Docs, roadmap, handoff | `docs/handoff-status` | 52 | This change |

Merge `origin/main` into each branch first (see the shared-file notes in section 6), then run the
gates, finish the remaining tasks and mark the PR ready.

Leftover worktrees from planning and earlier slices (`docs/decisions-*` branches and the
`00N-*` worktrees) are merged and can be removed with `git worktree remove`.

## 3. Open questions for the owner

Everything else was decided on 2 Dec 2026 (the plan defaults were accepted; see each plan's
"Decisions" section). Still open, each with the plan's interim default in use:

| Where | Question |
|---|---|
| 005 Q1 | The answer was left blank: how a statement line's payee and UPI fields are read (the plan default is used). |
| 010 Q1 | How income and expense are attributed to members in the responsibility view. |
| 013 Q14 | Whether a changed past month may be re-recorded. |
| 017 OQ1 | Gain basis on disposal (cost against carried value). |
| 018 Q8 | A premium paid from an account outside the household's records (conflicts with the spec; T045 and part of T012 are gated). |
| 019 OQ-14 | Whether a co-owner's pending entries appear in the property P&L (interim rule: they do not). |
| 021 | The assistant (F18) has not had its clarification pass. Run `/speckit-clarify` on it first. |

## 4. What to do next, in order

1. Merge or finish the in-flight work in section 2.
2. Implement **016 Tax planner, 017 Assets, 018 Insurance, 019 Property, 020 Credit score,
   021 Assistant, 022 Design system**. Features are independent enough to run two or three in
   parallel; see the merge notes in section 6.
3. Finish **002 Accounts** (section 1) and the real gaps in 001 (T107 to T109).
4. Burn down [pending-work.md](pending-work.md): the Playwright and axe runs, usability and
   performance runs, live-service checks (email, Telegram, web push, price feeds), Tesseract, and the
   other items that need a running stack or people.
5. Run `/speckit-analyze` on a feature after any large change to its tasks.

## 5. How to build a feature

1. `git fetch`, then branch from `origin/main` into a new worktree. Name the branch
   `feat/NNN-name`.
2. Set `.specify/feature.json` to `{"feature_directory":"specs/NNN-name"}`. It is git-ignored.
3. **Open a draft PR with your first commit** and keep it current (constitution 1.8.0). Commit small
   and often, push after each commit, and merge `origin/main` into the branch regularly.
4. Run `/speckit-implement` for the feature. Tick a task only when its tests pass.
5. Run the gates. From `backend/`:
   `TEST_DB_NAME=test_truestead_NNN uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider`,
   then ruff, mypy and `uv run --with import-linter lint-imports --config ../.importlinter`. For the
   frontend use the scripts in `frontend/package.json` (lint, typecheck, unit tests with coverage).
   Write all test output under the system temp directory, never into the repo.
6. Defer only tasks that truly need external tooling, a running full stack (Playwright), live
   services, real fixtures or people. Append them to `docs/pending-work.md` under a
   `NNN Feature name` heading with the task ID, what it is and what it needs.
7. Update the feature's row in [roadmap.md](roadmap.md) and mark the PR ready for review.

## 6. Gotchas learned the hard way

- **Never `git add -A` in the main checkout.** It holds uncommitted work and ignored files; a bulk add
  once committed test-output files (`full*.txt`, logs) onto `main`, and later a mistaken `cd` made a
  commit land on local `main`. Check `git branch --show-current` and the directory first.
  `.gitignore` now ignores root-level test output.
- **The main checkout is not authoritative.** Local `main` lags `origin/main` and has uncommitted edits
  (`backend/tools/dev_postgres.py`, a database connect timeout in `backend/config/settings.py`, and an
  ignore entry). Branch from `origin/main`. The local branch `sync/origin-main` tracks it.
- **Test databases collide.** All runs share one Postgres. Set `TEST_DB_NAME` per worktree
  (settings read it). `pytest-xdist` is used with `uv run --with`, so no dependency changes.
- **Fixtures.** Anonymised fixtures go under `tests/fixtures/anonymised/` (any depth). The
  `.gitignore` exception covers that path, but `*.csv`, `*.pdf` and similar are ignored elsewhere on
  purpose. Fixtures must be tiny and synthetic.
- **Shared files conflict on every merge** because each feature adds entries: `.importlinter`,
  `backend/config/settings.py` (installed apps), `backend/config/urls.py`, `backend/config/celery.py`,
  `backend/pfm/common/db.py` (table lists), `backend/tests/contract/test_schema.py`,
  `frontend/src/components/layout/AppShell.tsx`, `frontend/vitest.config.mts`, `.env.example`,
  `docs/pending-work.md`, `docs/roadmap.md`. Resolve by keeping both sides.
  - Git interleaves `.importlinter` sections and breaks it. Rebuild it as `main`'s file plus your
    new contract sections, then add your modules to the `layers` and `domain-pure` contracts and
    run `lint-imports`.
  - `docs/pending-work.md` is organised in `## NNN ...` sections; take `main`'s file and replace only
    your own section.
  - Keep edits to these files small and additive to reduce conflicts.
- **Windows and Git Bash.** Set `MSYS_NO_PATHCONV=1` for `git show origin/main:path`. Quoted
  `python -c` with newlines can fail through the pyenv shim; run a script file instead.
- **Agent sessions cannot run `git commit` when another agent tells them to** (the permission
  classifier blocks it). In this project a coordinating agent committed, pushed and merged on the
  sessions' behalf. A person or a single agent working directly should just follow section 5.
- **Usage limits.** Long runs can stop on a usage limit or die mid-command; the session list shows
  `working` only when it really is. Resume with a message that says to check `git status` and the
  ticked tasks first.
- **Known test noise.** `tests/property/cards/test_emi_principal.py` has a flaky Hypothesis health
  check; `@axe-core/playwright` has a known type error under tsc.

## 7. Merge history on `main` (PR numbers)

Planning and decisions for 005 to 021: 1 to 34. Open draft PRs: 52 (docs), 53 (014), 54 (015), 55 (coverage tests). Then: 35 local work sync, 36 003 vault, 37
`TEST_DB_NAME`, 38 004 ingestion, 39 006 cards, 40 005 categorisation, 41 007 loans, 42 and 44
cleanups, 43 009 investments (first slice), 45 010 net worth, 46 009 plus fixtures, 47 008 bills, 48
011 reports, 49 013 health score, 50 009 readers, 51 012 forecast, 52 this handoff.

## 8. Other material

`prototype/` in the owner's checkout (untracked, not in git) holds a one-file UI prototype of all
features and a decision sheet of the planning questions. They are throwaway aids.
