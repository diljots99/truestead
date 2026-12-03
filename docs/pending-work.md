# Pending work

Tasks deliberately deferred while building the essentials of each feature. They need tooling, a running
stack or people, not more code. Each row names the task in the feature's `tasks.md`.

## 003 Document vault (F09): 129 of 138 tasks done

| Task | What | Needs |
|---|---|---|
| T024 | OCR accuracy gate (`TextRecognizer` Tesseract adapter and benchmark, SC-004) | Tesseract installed |
| T078 | Playwright and axe tests for search, light and dark | Running stack |
| T079 | Re-run quickstart scenario 3 and the OCR benchmark; record figures in research R8 | Tesseract, running stack |
| T088 | Playwright and axe tests for the viewer, including phone viewport | Running stack |
| T120 | Playwright and axe tests for delete and restore | Running stack |
| T133 | SC-003 usability script and recorded checklist (5 participants, 1,000-document vault) | People |
| T134 | Mutation testing of the tokeniser and access rules with mutmut; record in research R20 | mutmut run |
| T137 | Full gate set in order, with estimated versus actual time | Running stack |
| T138 | Walk quickstart scenarios 1 to 9 on synthetic fixtures; confirm definition of done | Running stack |

## 004 Statement ingestion (F03): 61 of 69 tasks done

| Task | What | Needs |
|---|---|---|
| T040 | Replace the synthetic reference layouts of the eight built-in readers (HDFC Bank, SBI, ICICI Bank, IDFC FIRST Bank, Union Bank, slice, OneCard, SBI Card) with readers built from the owner's own anonymised statements, add real alert readers, and measure SC-001 | The owner's anonymised reference statements |
| T064 | Playwright and axe tests for the statements, review and settings screens in light and dark | Running stack |
| T065 | GreenMail IMAP integration test in CI and the fixture anonymisation CI step (`tests/fixtures/anonymised/check_no_real_data.py` exists and has a unit test) | GreenMail, CI |
| T066 | SC-002 and SC-009 timing runs (a representative month in under 5 minutes of owner time; 500 lines in under 1 minute), then decide whether the batched ledger path (R13) is needed | Running full stack |
| T067 | Connector authorisation spike: the OAuth 2.1 authorisation server with PKCE and dynamic client registration (`django-oauth-toolkit`), per-caller token passthrough in the MCP adapter, the Gmail and Microsoft consent redirects (`/mailboxes/oauth/callback`), and Gmail token lifetime for a personal project (R18). Built now: revocable bearer grants, scopes, redaction, audit, the MCP adapter and the app-password mailbox path | The owner's assistant and Google and Microsoft apps |
| T068 | Mutation testing of the gate, matching and trimming with mutmut; record in research R18 | Long mutmut run |
| T069 | Walk quickstart scenarios 1 to 12 on synthetic fixtures against the full stack and confirm the definition of done | Running full stack |
| T062 | Close the coverage gap: the F03 code is at 94% line and branch (124 tests) against the 100% gate. Open spots: engine edge branches (bracket and Cr/Dr amounts, odd date formats, flagged continuation rows), pipeline and posting error paths, reader fix paths for existing samples, assistant and mail adapter error branches, `tasks.collect_mail` with a connected mailbox, the document layout for xls and unreadable sheets. Then run the whole backend suite once with `--cov` | More tests, then a full run of about 20 minutes |

## 005 Categorisation and budgets (F05): 136 of 150 tasks done

Built and tested: the backend for all eight stories, the optional AI suggestions, the frontend (triage, rules, proposals, payees, budgets, alerts, insights, UPI, settings, category totals) with Vitest at 100% on every F05 file, and the F05 backend modules at 100% line and branch coverage. Frontend gates: `pnpm lint`, `pnpm typecheck`, `pnpm test` (412 tests) pass.

| Task | What | Needs |
|---|---|---|
| T038, T069, T104, T113, T123, T131 | The Vitest halves are done and passing. Each task also names a Playwright axe scan in light and dark mode; those specs are written in `frontend/tests/e2e/f05/` but not run | A running full stack (Django, Next.js, Postgres) and `seed_dev_household` |
| T062, T079, T100 | Playwright flows (timed keyboard triage over 100 items, learning, budgets) written in `frontend/tests/e2e/f05/`, not run | The same running stack |
| T149 | Backend coverage gate. The F05 modules are at 100%. The whole backend measures 98.4% (`TEST_DB_NAME=test_truestead_005 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider`: 1,282 passed). Every remaining uncovered line is in F03 ingestion (`pfm/ingestion/**`, `pfm/accounts/application/ingestion_support.py`, `pfm/ledger/application/ingestion_port.py`) or F09 documents (`layout.py`, `passwords.py`). Frontend: all F05 files at 100%; the gaps are in `components/imports/*`, `components/documents/*` and `lib/imports.ts` | Tests for the 004 and 003 gaps, owned by those features (004 is still at 61 of 69 tasks) |
| T150 | Walk quickstart scenarios 1 to 12 | Running full stack and people |

Open question Q1 stays open: the engine uses the plan's default (the fallback adapter for UPI facts).

Known gaps inside ticked tasks: T012 added no new index (the existing line/version index serves the lookup); T010 left `assign` unchanged because the engine calls `tag_line` as the system actor, so `assign` stays owner/member only; T019 ships 56 starter rules, not about 150 (owner review, Q12); T042 access checks sit in the views and services, not a separate `access.py`; T089 share maths exists but the overview does not yet show per-member shares; T106 enqueues the alert task on commit without true debouncing; T013 filters live in `categorisation.application.triage.review_lines`, not in the ledger.
