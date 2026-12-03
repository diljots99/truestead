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

## 004 Statement ingestion (F03): 62 of 69 tasks done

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

## 005 Categorisation and budgets (F05): 139 of 150 tasks done

Built and tested: the backend for all eight stories, the optional AI suggestions, the frontend (triage, rules, proposals, payees, budgets, alerts, insights, UPI, settings, category totals) with Vitest at 100% on every F05 file, and the F05 backend modules at 100% line and branch coverage. Frontend gates: `pnpm lint`, `pnpm typecheck`, `pnpm test` (412 tests) pass.

| Task | What | Needs |
|---|---|---|
| T038, T069, T104, T113, T123, T131 | The Vitest halves are done and passing. Each task also names a Playwright axe scan in light and dark mode; those specs are written in `frontend/tests/e2e/f05/` but not run | A running full stack (Django, Next.js, Postgres) and `seed_dev_household` |
| T062, T079, T100 | Playwright flows (timed keyboard triage over 100 items, learning, budgets) written in `frontend/tests/e2e/f05/`, not run | The same running stack |
| T149 | Coverage gate. Backend is at 100% line and branch over all of `pfm` after merging main (1,522 tests, `TEST_DB_NAME=test_truestead_005 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider`). Frontend: every F05 file is at 100%; the whole is 99.6% lines and 97.0% branches because 17 files from F03 and F09 have gaps: `components/imports/{AiReadingSettings,ColumnMapper,ConnectorConsent,GateResultPanel,ImportActions,ImportStatusBadge,MailboxSettings,MonthOverview,PostedToday,ReaderList,ReviewReasonCard,ReviewSplitView,UploadStatements}.tsx`, `lib/imports.ts`, `components/documents/{DeletionImpactDialog,DocumentDetailView,UploadDropzone,VaultSettings}.tsx` (mostly `??` fallback branches) | Frontend tests for those F03 and F09 components, owned by those features |
| T150 | Walk quickstart scenarios 1 to 12 | Running full stack and people |

Open question Q1 stays open: the engine uses the plan's default (the fallback adapter for UPI facts).

Known gaps inside ticked tasks: T012 added no new index (the existing line/version index serves the lookup); T010 left `assign` unchanged because the engine calls `tag_line` as the system actor, so `assign` stays owner/member only; T019 ships 56 starter rules, not about 150 (owner review, Q12); T042 access checks sit in the views and services, not a separate `access.py`; T089 share maths exists but the overview does not yet show per-member shares; T106 enqueues the alert task on commit without true debouncing; T013 filters live in `categorisation.application.triage.review_lines`, not in the ledger.

## 006 Credit cards (F19)

110 of 117 tasks are done; the rows below are the rest, plus follow-ups found while building.

| Task | What | Needs |
|---|---|---|
| T104 | Performance runs for the dues list, card page and cost report against the plan targets (500 ms, 1 s, 1.5 s) | A 50,000-entry ledger fixture and a quiet machine |
| T105 | Playwright flows with axe, light and dark, for the card page and dues (`frontend/tests/e2e/cards.spec.ts`) | Running full stack |
| T084 (override control) | The cost report page shows totals and counts, but not the per-line list with the control that overrides a line's charge type (the API `PUT /cards/{id}/line-types/{entryId}` and its audit are built and tested) | Frontend work and a browser check |
| T100 (forms) | The billing-cycle page is read-only: the forms to set a cycle and confirm a proposal, and to add or close an add-on card, are not built (the API endpoints are built and tested) | Frontend work and a browser check |
| T107 (CI part) | Add the cards gates to the CI workflow: the 100% gate over `pfm.cards` (it is already inside the global `fail_under`), the schemathesis run against the F19 contract and the drift check including F19 | CI access |
| T108 (live part) | Walk the quickstart scenarios on the running stack with the `seed_f19_fixtures` command (not written: the scenarios run as automated tests, see `specs/006-credit-cards/quickstart-results.md`) | Running full stack |
| T025, T056, T078 (real data) | The golden statements, EMI statements and FY2025-26 charge list are synthetic. Replace them with the owner's own anonymised slice, OneCard and SBI Card statements, then re-run SC-001 and SC-006 against the Phase A total and refine `charge_rules_v1.json` (OQ-8) | The owner's anonymised statements |
| T019 (response checks) | schemathesis against `contracts/openapi.yaml` checks responses too. The served paths and methods match the contract (a test enforces it), but the implemented response bodies differ from the contract's schemas: lists return `results` and `next_cursor` rather than `items`; bills, cards and EMI plans use the field names in `backend/pfm/cards/application`. Either update the contract to the implemented shapes or reshape the responses, then run schemathesis | A decision on which side moves |
| OpenAPI bundle | `backend/tools/bundle_openapi.py` does not include the F19 contract: its `Statement`, `Bill` and `Money` component names collide with F02's and merging them breaks the generated frontend types. The frontend types the cards responses by hand in `frontend/src/lib/cards.ts` | Rename the F19 schemas (for example `CardStatement`), then add F19 to the bundle |
| OQ-6 ledger treatment | An outside payment is recorded with its payer and treatment and counts for bill status once confirmed, but the gift treatment does not yet post a "gift received" income entry and the loan treatment waits for F05 (it stays unconfirmed, with a note) | F04 categories and F05 |
| F03 breakdown | F03's real card hook carries only totals (previous balance, purchases, payments, total due), so statements it records have no due date, no minimum and no fee, interest or GST split: the bill shows "Due date unknown" until the owner enters it, and only purchases and payments are compared with the posted lines. The F03 card readers need to read the full summary, due date and minimum, and call `cards.application.public.record_statement` with a `CardSummary` | F03 reader work |
| F03 gate | F03 does not yet call `card_summary.check` before posting, so a statement whose figures do not add up is recorded with no summary (the hook returns the failure) rather than held for review | F03 posting change |

## 008 Bills and obligations (F08)

Backend (`pfm.obligations`, `pfm.notifications`) is built and tested; the screens are partly built. Siblings
005 (categorisation) and 007 (loans) are now in the tree but do not implement F08's ports yet, and ingestion's bill readers (004) do not read
bills yet, so F08 runs on null adapters and the contract fakes in `backend/tests/fakes/`. The rows below are
the rest.

| Task | What | Needs |
|---|---|---|
| T039, T064, T079, T094, T109, T139 | Playwright flows with axe, light and dark, for upcoming, obligations, matching, reminders, notification settings and subscriptions | Running full stack |
| T037, T038 | The Upcoming page lists what is coming up with totals; the horizon and filter controls and the calendar page (`/upcoming/calendar`) are not built (the API is built and tested) | Frontend work and a browser check |
| T060 to T063, T078, T093, T108, T119, T128, T138 | Screens that write or drill down: the obligation form, occurrence detail (`/occurrences/[id]`), advance-payment dialog, duplicate merge dialog, proposal inbox and credit assignment, alert timing settings, delivery history (`/alerts/history`), mandate form and subscription alert answers. Built: Coming up, Bills and payments (list), Subscriptions (list and yearly total), Alerts (inbox), Reminders (channel settings), the shared status badge | Frontend work and a browser check |
| T026, T032 | Shared occurrence row and Vitest tests for the calendar. The upcoming table, status badge, subscription table and channel settings have Vitest tests | Frontend work |
| T005, T153 | Anonymised reference bills (two or more billers, email and PDF, a failing-total bill, an unreadable bill) and the 100% exactness test over them. The tests use synthetic `BillRead` values; the folder `tests/fixtures/anonymised/bills/` has a README only | The owner's anonymised bills, and the ingestion bill readers (004) |
| T008 | `pnpm generate:api` runs, but `backend/tools/bundle_openapi.py` does not include the F08 contract (nor F19's), so the pages type their responses by hand in `frontend/src/lib/obligations.ts` | Rename colliding schemas, then add F08 to the bundle |
| T142 | Performance runs: Upcoming for 200 occurrences under 500 ms and matching under 5 s after commit | A quiet machine and a seeded household |
| T143 | Schemathesis run and the OpenAPI drift check in CI. The served operations equal the contract (a test enforces it); response bodies are not checked against the contract's schemas | CI access |
| T145 | Accessibility and design-token pass with axe and a copy review of the new screens | Running stack |
| T146 | Walk quickstart scenarios 1 to 22 on the running stack and record results in `quickstart.md`. The scenarios run as automated tests | Running full stack |
| T147 | Coverage is below the 100% gate on the two new modules (see the figures in the hand-over note); the gap is edge branches in `pfm.obligations.application` (generation clipping and race paths, mandate and match error branches, `parse`, `reminders` resolvers) and the delivery task wrappers. Frontend Vitest thresholds were not checked | More tests |
| T149 | Wire `obligations.application.export` and `notifications.application.export` into the F01 household export (the functions are built and tested) | F01 export registration point |
| Acceptance files | The acceptance scenarios US1 to US8 (T030, T046, T068, T084, T098, T121, T131) are exercised by the integration tests, not by dedicated `tests/acceptance` files (only the match-rate test, T150, is there) | Reorganise or add tests |
| T031, T082 | A dedicated unit test for the Upcoming totals and a property test that no alert is scheduled for a closed occurrence. Both behaviours are asserted in the integration tests | More tests |
| 005 and 007 adapters | `RecurringProposalFeed` (005) and the card (006) and loan (007) `ObligationFeed` implementers are not written; null adapters are used | Features 005, 006 wiring and 007 |
| Providers | Real email, Telegram and web-push sending was tested only against stub transports. Needs a bot token and a VAPID key pair in the deployment environment | Credentials and a deployment |
## 007 Loan management

119 of 128 tasks are ticked, and each ticked task has passing tests. Backend: `TEST_DB_NAME=test_truestead_007 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` passes all 1,624 tests after merging main and 005 (total coverage 100%). Two property tests (cards EMI, categorisation redaction) had failed intermittently on Hypothesis's input-speed health check under parallel load, with no code defect: `tests/conftest.py` now loads a Hypothesis profile that suppresses that check, and `config/settings.py` reads `TEST_DB_NAME`. `pfm.loans` and the loan ledger and accounts ports are at 100% line and branch coverage; ruff, ruff format, mypy on the loans code and import-linter (13 contracts) are clean. Frontend: `pnpm exec vitest run --coverage` passes 338 tests, `pnpm exec eslint .` and `pnpm exec tsc --noEmit` are clean, and every loans file is at 100%. The frontend global coverage threshold still fails (99.2% statements, 97.1% branches) only because of gaps in other features' files, all already on main: documents (`DeletionImpactDialog`, `DocumentDetailView`, `UploadDropzone`, `VaultSettings`, `ExtractionStatusBadge`), imports (`AiReadingSettings`, `ColumnMapper`, `ConnectorConsent`, `GateResultPanel`, `ImportActions`, `ImportStatusBadge`, `MailboxSettings`, `MonthOverview`, `ReviewReasonCard`, `ReviewSplitView`, `UploadStatements`, `PostedToday`, `ReaderList`) and `lib/imports.ts`.

Deviations from the plan: the loan number reuses F02's encrypted account number (no separate columns on `Loan`); all loan tables are in one migration `loans/0001_initial`; the SOA overlap guard is an advisory-lock trigger (no `btree_gist`); routes follow the 007 OpenAPI contract; `adapters.py` lives in the application layer; the `loan_soa` ingestion kind takes already-extracted rows (`fields["rows"]`, or `fields["loans"]` for a statement covering several loans).

Needs real lender fixtures: T054 (golden-file test of the InCred reader) and T061 (the InCred reader definition itself) need real anonymised InCred statements made anonymous by the owner.

Needs a running full stack or people: T039, T052, T068, T084 (the Playwright flows; their Vitest parts are done), T117 (axe scan in light and dark), T125 (timed import and reconcile flow), T118 (quickstart scenarios 1 to 24 end to end with timings and the run-time estimate). T120 is done (roadmap status updated; Q1 to Q14 are recorded as resolved in the plan).

Merge notes: the loans module is registered in `config/settings.py`, `config/urls.py` and `config/celery.py` (`loans.nightly`). New migrations are `accounts/0009_loan_types` and `ledger/0014_loan_reference` (renumber if 005 adds its own). Shared files extended: `pfm/common/db.py` (append-only tables), `.importlinter`, `tests/contract/test_schema.py`, the system-account count in `tests/integration/common/test_identity.py` (now 12), and `AppShell.tsx` (Loans nav item). Running several pytest sessions at once on one machine can leave `test_truestead` held by a hung run; drop it before rerunning.
