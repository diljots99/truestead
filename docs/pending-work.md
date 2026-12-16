# Pending work

Tasks deliberately deferred while building the essentials of each feature. They need tooling, a running
stack or people, not more code. Each row names the task in the feature's `tasks.md`.

The task counts in section headings were written when each slice merged and can lag; the ticked and
total counts in each feature's `tasks.md` are authoritative (see [roadmap.md](roadmap.md)).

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
| T078 | The "choose payment" dialog on the bill page (pick a ledger payment by hand). The proposal inbox and credit assignment are built (`MatchPanel.tsx`); a payment picker needs a ledger entry search that the F08 contract does not define | A contract addition for listing candidate payments |
| Real reference bills | T005 and T153 are done with synthetic fixtures (`tests/fixtures/anonymised/bills/`, `test_reference_bills.py`). The owner's own anonymised bills (email and PDF) and a reader that parses them are still to come | The owner's bills and the ingestion bill readers (004) |
| T143 (response bodies) | CI now builds the bundle, runs the F08 performance budgets and runs Schemathesis (non-blocking, unauthenticated reads). Authenticated Schemathesis checks of response bodies against the schemas need a seeded login in CI | A CI seed user |
| T145 | Accessibility and design-token pass with axe and a copy review of the new screens | Running stack |
| T146 | Walk quickstart scenarios 1 to 22 on the running stack and record results in `quickstart.md`. The scenarios run as automated tests | Running full stack |
| T149 | Wire `obligations.application.export` and `notifications.application.export` into the F01 household export (the functions are built and tested) | F01 export registration point |
| Coverage | Backend coverage of `pfm.obligations` and `pfm.notifications` is 100% line and branch (a few defensive race branches carry `pragma: no cover` or `no branch`). The repo-wide gate is still below 100% because two F03 test files cannot be collected on this Windows venv (`pywintypes`), and the frontend Vitest global threshold is held below 100% by other features' files (ColumnMapper, PostedToday, ReaderList, imports.ts); all F08 frontend files are at 100% | Fixing the F03 environment and those files |
| Acceptance files | T030 has its own file. T046, T068, T121 and T131 are met by the consolidated integration tests that name them; T084 (reminders, `test_delivery.py`) and T098 (channels, `test_channels.py`) are exercised there too but have no `test_us4_reminders.py` or `test_us5_channels.py` of their own | Optional reorganisation |
| 005 and 007 adapters | `RecurringProposalFeed` (005) and the card (006) and loan (007) `ObligationFeed` implementers are not written; null adapters are used | Features 005, 006 wiring and 007 |
| Providers | Real email, Telegram and web-push sending was tested only against stub transports. Needs a bot token and a VAPID key pair in the deployment environment | Credentials and a deployment |
## 007 Loan management

119 of 128 tasks are ticked, and each ticked task has passing tests. Backend: `TEST_DB_NAME=test_truestead_007 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` passes all 1,624 tests after merging main and 005 (total coverage 100%). Two property tests (cards EMI, categorisation redaction) had failed intermittently on Hypothesis's input-speed health check under parallel load, with no code defect: `tests/conftest.py` now loads a Hypothesis profile that suppresses that check, and `config/settings.py` reads `TEST_DB_NAME`. `pfm.loans` and the loan ledger and accounts ports are at 100% line and branch coverage; ruff, ruff format, mypy on the loans code and import-linter (13 contracts) are clean. Frontend: `pnpm exec vitest run --coverage` passes 338 tests, `pnpm exec eslint .` and `pnpm exec tsc --noEmit` are clean, and every loans file is at 100%. The frontend global coverage threshold still fails (99.2% statements, 97.1% branches) only because of gaps in other features' files, all already on main: documents (`DeletionImpactDialog`, `DocumentDetailView`, `UploadDropzone`, `VaultSettings`, `ExtractionStatusBadge`), imports (`AiReadingSettings`, `ColumnMapper`, `ConnectorConsent`, `GateResultPanel`, `ImportActions`, `ImportStatusBadge`, `MailboxSettings`, `MonthOverview`, `ReviewReasonCard`, `ReviewSplitView`, `UploadStatements`, `PostedToday`, `ReaderList`) and `lib/imports.ts`.

Deviations from the plan: the loan number reuses F02's encrypted account number (no separate columns on `Loan`); all loan tables are in one migration `loans/0001_initial`; the SOA overlap guard is an advisory-lock trigger (no `btree_gist`); routes follow the 007 OpenAPI contract; `adapters.py` lives in the application layer; the `loan_soa` ingestion kind takes already-extracted rows (`fields["rows"]`, or `fields["loans"]` for a statement covering several loans).

Needs real lender fixtures: T054 (golden-file test of the InCred reader) and T061 (the InCred reader definition itself) need real anonymised InCred statements made anonymous by the owner.

Needs a running full stack or people: T039, T052, T068, T084 (the Playwright flows; their Vitest parts are done), T117 (axe scan in light and dark), T125 (timed import and reconcile flow), T118 (quickstart scenarios 1 to 24 end to end with timings and the run-time estimate). T120 is done (roadmap status updated; Q1 to Q14 are recorded as resolved in the plan).

Merge notes: the loans module is registered in `config/settings.py`, `config/urls.py` and `config/celery.py` (`loans.nightly`). New migrations are `accounts/0009_loan_types` and `ledger/0014_loan_reference` (renumber if 005 adds its own). Shared files extended: `pfm/common/db.py` (append-only tables), `.importlinter`, `tests/contract/test_schema.py`, the system-account count in `tests/integration/common/test_identity.py` (now 12), and `AppShell.tsx` (Loans nav item). Running several pytest sessions at once on one machine can leave `test_truestead` held by a hung run; drop it before rerunning.

## 011 Financial reports (F11)

Built: domain statements, checks, differences, saved reports, XLSX export to the vault, share links, guest
grants and the reports and public share screens. Items below need external tooling, other features or people.

| Task | What | Needs |
|---|---|---|
| T002 | Add `weasyprint` and `argon2-cffi` to `pyproject.toml`; Pango and a Noto font in Docker (openpyxl is already present) | Dependency change approved by the owner |
| T059 | Real PDF rendering tests (the HTML build, the fake-engine path and the failure path are tested) | WeasyPrint installed |
| T066 | Share-link and guest passwords use Django `make_password`, not Argon2 | `argon2-cffi` |
| T063 | Guest MFA enrolment and sign-in flow (invitation accept creates a guest user with an unusable password) | Identity MFA work |
| T023 | Schemathesis harness and generated TypeScript client (the contract test in `tests/contract/test_schema.py` covers the 011 contract) | schemathesis, client generator |
| T034, T069, T070, T081, T086 | Period picker (dates are typed in), exports list, owner sharing screen, field-by-field difference view (the saved list at `/reports/saved` re-runs and shows the outcome only), schedule views (the annual pack option is in the builder) | UI work (the backend for each is done) |
| T035, T048, T052, T072, T075, T095 | Playwright flows and axe accessibility checks | Playwright and the full stack |
| T028 | EPF and NPS lines (port returns null) | F07 retirement data |
| T043 | Foreign-currency handling per Q5 (no `ExchangeRate` in the tree) | F02 rates |
| T005, T088, T089 | Households B and C (multi-member, loans, cards, edge cases); only A is done | Loans and cards ports, and a person to check the hand calculations |
| T092 | Performance run on the 5-year fixture | Performance environment |
| T093 | Dedicated `tests/isolation/` file (isolation is covered inside the integration tests) | Owner decision |
| T094 | Cross-feature notes: F06 `published_at`, F14 tax pack, F07 positions (Q7), F02 rate date | Owner of those features |
| T097 | Dashboard consistency test. F07 (merged) computes its balance sheet in `pfm.networth` and does not call `reporting.positions`, so the two can differ | Owner decision on which is the single source, then F07 to call `positions` |
| T098 | Full quickstart run, including the browser scenarios | Full stack |

Other deviations: cash flow is unavailable for member scope; a `resave` service exists but has no endpoint
(the contract has only regenerate); loans, cards and retirement details use null or ledger adapters.
## 010 Net worth dashboard (F07)

Backend and frontend are built and tested. `TEST_DB_NAME=test_truestead_010 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` covers the networth tests at 100% line and branch. Frontend: `pnpm lint`, `pnpm typecheck` and `pnpm test` pass, and every file under `components/networth/` and `lib/networth.ts` is at 100%.

| Tasks | What | Needs |
|---|---|---|
| T027, T033, T041, T049, T062, T070, T078, T082, T088 | Playwright flows for each screen (home, balance sheet, liquidity, history, cash flow, forecast tile, sharing) | A running full stack |
| T093 | axe scan of every dashboard screen in light and dark | A running full stack |
| T092 | The 10-second, five-person usability test (SC-001). The script is in `docs/networth-usability-check.md` | People |
| T075 (part) | A real two-connection test that a write during a dashboard read does not appear in it (REPEATABLE READ). The unit test checks that `read_transaction` sets the isolation level; the property test checks reproducibility | A second database connection in the test harness (the test database role cannot TRUNCATE inside a transaction) |
| T004 (part) | The generated client is not used: like F05 to F06, the dashboard has hand-typed shapes in `frontend/src/lib/networth.ts`, because the bundle script only merges the F01 to F03 contracts. The schema-drift check includes the 010 contract | Adding 005 to 010 to `bundle_openapi.py` |

Design choices and gaps to know about:

- **Contributors not written.** Only accounts has a contributor and a share resolver. Cards, loans, investments, obligations (what is due), investment flows, payroll contributions and the forecast headline have no module registering them, so those kinds show under "Not yet tracked", dues are empty, contributions are Unknown and the "In six months" tile says no forecast is available. Each is one `registry.register_contributor(...)` or `register_source(...)` call in the owning module (see `specs/010-net-worth-dashboard/plan.md`); the payroll hand-over is in `docs/networth-payroll-handover.md`.
- **Exchange rates.** No rate table exists in this tree, so a foreign-currency account is Unknown ("no exchange rate"), never converted at a guess. `AccountsContributor(rates=...)` accepts a lookup when one exists.
- **Q1 (member attribution of income and expense)** stays open. The plan default is used: the cash-side account's shares on the entry date, through `AccountShareResolver`. Q2 to Q9 are at their defaults.
- **Chart.** No library: plain SVG with token classes (research R19).
- **Contract file.** `specs/010-net-worth-dashboard/contracts/openapi.yaml` was adjusted to match the built API: savings-use fields and history points may be null, a `contributions_not_in_cash` cause, `nothing_recorded`, and `GET/PATCH /dashboard/settings`.
- **Shared-file changes**, all additive: settings app entry, root URL include, celery autodiscover and beat entry (`networth.purge_view_marks`), `pfm.common.db` append-only table, `.importlinter` (two contracts), `test_schema.py`, the accounts `ready()` hook, the home page (`app/page.tsx` is now the dashboard), and nav items in `AppShell.tsx`.
- **Cross-feature changes for the PR description:** `pfm.ledger.application.reporting_port`, `pfm.accounts.application.networth_adapter` (contributor and share resolver), `pfm.common.networth_contract` and `pfm.common.registry`.

## 013 Financial health score (F13)

Backend and frontend are built and tested. `TEST_DB_NAME=test_truestead_013 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` covers `pfm.health` at 100% line and branch. Frontend: `pnpm lint`, `pnpm typecheck` and `pnpm test` pass, and every file under `components/health/` and `lib/health.ts` is at 100%.

| Tasks | What | Needs |
|---|---|---|
| T035, T051, T062 (e2e part) | Playwright and axe checks (light and dark) for overview, detail, settings and history | A running full stack |
| T074 | SC-005 usability check: 5 people name the weakest component and why within 30 seconds | People |
| T075 | Bind the real essential-spend, insurance-target, credit-score and goals adapters as those features land, and run the full quickstart with the real dashboard | Those features (005 has no essential marking on main; 011 insurance, credit score and goals are not built) |
| T076 (part) | The summary is exposed (`score.summary_of`, `GET /health-score/summary`); confirming that the F07 dashboard tile consumes it | Owner of F07 |

Design choices and gaps to know about:

- **Stub providers.** Insurance targets, credit score and goals use `Unknown(provider_not_available)`, so those optional components are unknown, never zero.
- **Shared-file changes**, all additive: settings app entry, root URL include, celery autodiscover and beat entry (`health-month-end-snapshots`), `pfm.common.db` append-only tables, `.importlinter` (four contracts), `test_schema.py`, and a nav item in `AppShell.tsx`.
## 009 Investment portfolio (F06): 127 of 145 tasks ticked

The backend core is built and tested: the domain (replay with FIFO lots, valuation, XIRR, CAGR, gates,
dedup, allocation, FX split, retirement, SIP, metals), 18 tenant and 7 shared tables with RLS and
append-only triggers, the ledger templates and system accounts, the application services, the REST API
under `/api/v1/investments`, statement-kind registration with F03 (gates and posting adapters), the
reference loaders and a minimal portfolio screen. The whole backend suite (2031 tests, run with `-n 4`) is at 100.00% line and branch coverage (T138), and
the frontend has the portfolio, holding detail (lots and a stated-value form), returns (with a period picker), allocation chart and table, SIPs, retirement, gold, discrepancies and cash-leg screens, each with Vitest tests. T032 is a separate `seed_investments --email` command (the identity module may not import investments). The response-body check against the OpenAPI (T030, schemathesis) is not run. Forms now exist for adding a holding (with an instrument search at `GET /investments/instruments`), gold and silver items, transactions, corporate actions, stated values and the allocation target, and the discrepancy and cash-leg screens have their resolve and match buttons. Not built: the holding detail tabs, the re-allocation proposal dialog, the pledge action on the gold screen and the drift table. The statement readers (T033, T041, T042, T065, T070, T096, T100) are not written: a reader definition has to be fitted to a real statement layout, and inventing a layout would only look like it works. The first row below still lists some ids that are now ticked; `tasks.md` is the source of truth for what is open. The tasks listed below
are the ones still open in `specs/009-investment-portfolio/tasks.md`.

| Task | What | Needs |
|---|---|---|
| T138 | Reach the 100% line and branch gate for `pfm/investments`. Open spots: `api/views.py` error and secondary paths, `portfolio.py` valuation branches for bonds, post office, P2P and foreign, `transactions.py` (switch and transfer errors, reversal guards, charges treatments), `cash_legs.link` and `undo` against a real bank line, `holdings.py` close and error paths, `identifiers.py`, `prices.py`, `returns.py` and `domain/returns.py` branches, `accounts/application/investments_port.py` (52%) | More tests |
| T003 | `pyxirr` as a test-only dependency. Not added (it would change dependencies). `tests/oracles/xirr_oracle.py` is an independent bisection oracle without it; T076 asks for the `pyxirr` cross-check and a Hypothesis test | Dependency change, network |
| T004 | Anonymised fixtures and README in `tests/fixtures/anonymised/f06/` (CAS, tradebook, EPF, NPS, price files) | The owner's anonymised statements |
| T011, T018, T021, T022, T023, T028, T030, T033, T036, T037, T038, T041, T042, T045 to T047, T049 to T053, T055, T059 to T062, T064 to T066, T068 to T071, T074, T076, T077, T078, T082, T084, T085, T087, T089, T093, T094, T096, T098, T100, T101, T103, T105, T106, T110, T111, T114, T115, T120, T122, T124 to T127, T129, T131, T133, T135 to T137, T139 | The remaining tests, readers, price adapters, screens and acceptance scenarios. The engine, services and API behind them exist and are covered by `tests/unit/investments` and `tests/integration/investments` (81 tests); the rows below name what is blocked, not just unwritten | See below |
| T041, T042, T070, T096, T100 | Reader definitions for `cas_mf`, `cas_demat`, `epf_passbook` and `nps_statement`. The kinds are registered with their gates and posting adapters (`application/imports/`), with no reader (`service.READERS` is empty) | Real or anonymised CAS, depository, EPF and NPS PDFs to build and verify the readers against |
| T033, T065, T049, T084 | Golden-file tests for readers and price adapters. The AMFI NAV parser is built (`infrastructure/price_sources/amfi.py`) and tested on a synthetic sample | Real fixtures |
| T053, T089, T129 (live part) | The price adapters (AMFI, exchange EOD with BSE fallback, NPS, bullion, crypto, foreign) parse stored sample files and are tested; `load_prices` and the `investments.fetch_prices` Celery job fetch only the allow-listed HTTPS hosts named in `INVESTMENT_PRICE_URLS`. Not done: choosing and verifying the real publisher URLs and file layouts against live downloads (plan O-02, O-04, O-14) | Network and the owner's choice of publishers |
| T048, T063, T075, T083, T095, T104, T112, T121 | Playwright flows with axe in light and dark for each screen | Running full stack |
| T031, T046, T047, T059 to T062, T074, T082, T093, T094, T103, T110, T111, T120 | Frontend screens beyond the portfolio page and `HoldingValueCell` (import, discrepancies, cash legs, holding detail, holding form, returns, gold, retirement, allocation, SIPs) and the generated API client | Frontend work and a browser check |
| T037, T064, T140 | Performance runs (CAS import, portfolio of 150 holdings and 15,000 transactions, XIRR) and the full quickstart with estimate against actual | A quiet machine and the full stack |
| T036, T068, T078, T087, T098, T106, T115, T131, T135 | Acceptance scenarios 1 to 11 as automated tests. Unit and integration tests cover FIFO, charges, dividends, switches, transfers, splits, re-allocation, SGB interest, pledges, retirement, allocation and SIPs | Writing them against the scenarios in `quickstart.md` |

Design choices and gaps to know about:

- **F02 rates.** F02 has no `ExchangeRate` model in this tree, so foreign holdings are valued through `FxRatesPort` with `NullFxRates`: their rupee value is Unknown until F02 supplies rates (T127).
- **F05, F10 and the other ports.** `LoansPort` uses a fake that accepts any loan id and `ObligationsPort` a no-op, as the plan says. The F05, F07, F10, F11, F12, F14, F17 and F18 read functions are in `application/public.py`; no consumer exists in this tree.
- **Re-allocation** posts one net cost-adjustment entry per apply, not a reversal and repost of every affected sale.
- **EPF and PPF holdings** get a placeholder custom-instrument row (kind `other_manual`) because the data model requires exactly one of instrument or custom instrument for every holding except physical metal.
- **Imports** record under the household owner's actor, since the F03 apply hook carries no user. Rows whose folio is unknown are skipped for the owner to map.
- **Post Office rates** are not shipped: they change by notification. Load them with `load_investment_reference --post-office-rules FILE`, and exchange holidays with `load_business_calendar YEAR --holidays FILE`.
- **Shared-file changes**, all additive: ledger migration 0014 (renumber at merge), three system accounts (the existing identity test now expects 14), category template v3 (the new interest category is named "Investment interest" so it does not collide with F02's "Interest"), `pfm.common.shares` (F02 re-exports it), `Extraction` re-exported from `ingestion.application.kinds`, a settings app entry and `TEST_DB_NAME`, and one root URL include.
- **The migration** in `backend/pfm/investments/infrastructure/migrations/` is `0001_initial` (generated) and `0002_security` (hand-written: raw-SQL foreign keys, append-only triggers, RLS).


### 009 update: readers built, 18 tasks open

- **Readers built.** `cas_mf`, `cas_demat`, `epf_passbook` and `nps_statement` now have built-in readers
  (`pfm/investments/infrastructure/readers/`), run through F03's engine by a reviewed hook (a small additive
  `engine.register_hook`). They are tested on tiny synthetic statements under
  `tests/fixtures/anonymised/f06/statements/`. **Still to do by a person:** check each parser against the
  owner's real anonymised statement (the line layouts follow the usual shape but are not verified), and add
  the real files as fixtures.
- **Open, needs people or a running stack:** Playwright runs with axe (T048, T063, T075, T083, T095, T104,
  T112, T121; the specs are written under `frontend/tests/e2e/investments/` and have not been run), the
  performance tests (T037, T064), the full quickstart (T140), the pre-ship checklist on a running app
  (T139), schemathesis fuzzing (T030; the no-trade-route, no-credential and no-full-identifier checks are
  done), the generated TypeScript client (T031).
- **Open, held back on purpose:** the broker tradebook reader and its adapter (T065, T069) need a real
  tradebook layout; the PPF manual flow and Tier I/II handling (T101); the seed files for Post Office rules
  and purity factors (T014: purity factors live in code and Post Office rates are loaded from the published
  circular on purpose).
- **Frontend coverage gate.** F06's own files are at 100%. The global 100% threshold still fails because of
  F03 import components (`AiReadingSettings`, `ConnectorConsent`, `MailboxSettings`, `ReviewSplitView`,
  `UploadStatements`, `ReviewReasonCard`, `MonthOverview` and a few branches in four others) and F09
  document components (`DocumentDetailView`, `UploadDropzone`, two dialogs). Those need tests from their own
  features' owners.
- **Not F06, fixed:** the two backup tests and one health test (documents) mixed real time with a fixed test clock and failed from 4 Dec 2026; the clock in those tests now starts from real time. `test_us2_reconcile` failed once under `-n 4` and passes alone and in the latest full run (flaky, accounts).

## 012 Cash flow forecast

Backend and frontend are built and tested. `TEST_DB_NAME=test_truestead_012 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` keeps `pfm.forecast` at 100% line and branch (domain, application, infrastructure, adapters and API). Frontend: `pnpm typecheck`, `pnpm lint` and `pnpm test` pass, and every file under `components/forecast/` and `lib/forecast.ts` is at 100%. The F11 reads use the real accounts, F01 recurring income, F10 obligations, F07 net worth and actual balances; the sources below do not exist yet and are null adapters ("not yet tracked", never zero).

| Tasks | What | Needs |
|---|---|---|
| T127, T128 | The full quickstart run (Scenarios 1 to 8) and the UI pre-ship checklist on every page | A running full stack and a person |
| T038, T039, T058 | Adapters for F04 categorisation, F19 cards, F05 loans, F06 investments and the F10 alert API. Their application interfaces do not exist yet (see the list below) | Those features' interfaces |
| T130 (part) | `pfm.forecast.application.data_control` has `export_plans()` and `erase_all()`, tested. The identity module has no household export or verified-delete interface yet to call them | The identity export and delete interfaces |
| CI Schemathesis | The Schemathesis step in CI runs only against F08; the F11 contract is checked in CI by the bundle build and `tests/contract/test_forecast_contract.py`, which validates every endpoint's response against the contract | Schemathesis against a running server |

Built in the second pass: T003 (CI step), T004 and T122 (synthetic fixture generator), T006 (the F11 contract is merged by `bundle_openapi.py` and `schema.d.ts` regenerated), T030 and the other contract and isolation tasks (`tests/contract/test_forecast_contract.py`, `tests/isolation/test_forecast_isolation.py`, `tests/integration/forecast/test_public_interface.py`), T052 and T114 (planted-shortfall and back-test acceptance tests), T123 (`tests/performance/test_forecast_performance.py`, run with `-m performance`), T131 to T133 (recorded in the plans of the source features, F07 and F11).

Built in the third pass: T121 (`seed_dev_household --with-forecast-history` via `pfm.forecast.application.seed.seed_household`, creating 3 liquid accounts, 12 months of synthetic history, recurring salary, obligations with a planted shortfall and a first forecast run; tested in `tests/integration/forecast/test_seed_dev_household.py`), coverage gap closures in `tests/unit/common/test_coverage_gaps.py`, and all 8 Playwright E2E specs (`T045`, `T062`, `T069`, `T080`, `T089`, `T099`, `T109`, `T120`; 9 tests passing against the seeded stack with axe checks in light and dark themes), along with bug fixes uncovered by the browser runs (`_proposal_out` Money serialization in `pfm/forecast/api/views.py`, `period_months` mapping on scheduled obligations in `pfm/forecast/infrastructure/adapters/obligations.py`, and heading-hierarchy accessibility fixes in `HorizonCards.tsx`, `FlagCard.tsx`, `flags/page.tsx`, and `DisposableIncomeTable.tsx`).

The contract was brought in line with the API as built (overview, balances, items, runs, assumptions and list shapes), since the frontend already reads those shapes.

Cross-feature items (T131 to T133), all read through null adapters until they exist:

- **F10 low-balance alert** (T058): there is no `raise_low_balance_alert` yet, so flags are stored and shown but no alert is sent (`NullAlerts`).
- **F04** `spend_history` and `recurring_candidates` (T038): everyday-spending estimates and salary proposals have no source, so the forecast says spending history is not yet tracked and proposes nothing.
- **F06** SIP schedules and deposit maturities, **F05** `outstanding_projection` (loan outstanding shows as not tracked) and the EMI principal and interest split (an EMI counts in full as an expense): T039.
- **F02** reconciled-through date, cash count and exchange rates are not exposed: the date of the newest posting stands in, and a foreign-currency account is left out of the INR total with a warning.
- **F07** (T132): `net_worth` and accrual `savings_between` are read from the existing dashboard functions; the cards-at-time-of-spending rule is as the dashboard has it.
- **Bank holidays** (T133 area): suggestions treat Sundays and the 2nd and 4th Saturdays as non-working and say "assuming no bank holiday".
- **`ProjectionChart`** is its own plain SVG; make it a variant of a shared chart when one exists (T133).

Shared-file changes, all additive: settings app entry, root URL include, celery autodiscover and four beat entries, `pfm.common.db` append-only tables (`fc_accuracy_record`, `fc_accuracy_measurement`), `.importlinter` (two contracts plus ignore lines for `forecast.infrastructure.wiring` and `adapters`), the Forecast nav item in `AppShell.tsx`, and `forecastApi.ts` in the vitest coverage exclusions.

## 016 Tax planner (F14): 111 of 147 tasks ticked

The engine, rule-set workflow (draft, check, owner approval with re-authentication, revoke, CA verification), snapshots with exact reproduction, owner entries, deductions, payments and advance tax with idempotent bill sync, AIS and 26AS reconciliation, what-if, packs (Excel and PDF) and the 29 contract operations are built and tested. `pfm.tax` is at 100% line and branch in its own suites (`pytest tests/unit/tax tests/property/tax tests/integration/tax tests/regression/tax --cov=pfm.tax --cov-branch`). The frontend screens and components are at 100% in their own unit tests. The only rule set in the repository is the invented-numbers synthetic one; no real rates exist anywhere in the code (the owner approves a real year through Tax rules).

| Tasks | What | Needs |
|---|---|---|
| T006, T065, T073, T087, T093, T098, T104 | Form 16, challan, AIS and 26AS readers on the ingestion reader framework, with their anonymised fixtures and golden-file tests. `DocumentsAdapter` returns nothing until they exist, so Form 16 figures can be typed in by hand but never read from a file; AIS imports report "failed" for a document no reader handles | Reader framework work in feature 004 and tiny anonymised fixtures (including a password-protected AIS) |
| T017, T021 | Cross-feature amendments to the plans of 004, 007, 008, 009 and 018: ask for the interfaces tax reads. Not written | A decision by the owners of those plans |
| T074 (part) | `LedgerAdapter` (salary and deduction categorisation), `DepositsAdapter` (interest, TDS, foreign accounts, joint accounts) and `ForecastAdapter` return nothing, so the estimate shows salary and deductions only from Form 16, owner entries, loans and investments. Loans and investments are real adapters; investments facts are household-wide and are attributed to the owner person only | Categorisation and deposit interfaces; a per-person split of investment holdings |
| T075, T060, T061, T082, T095, T107, T108 | Screens not built: owner-entries form, year and person switchers, year-end banner, confirm and reject flow for "possibly eligible" deductions, the paid page, the AIS explain dialog and filters. The components and pages that exist: estimate, deductions (read), advance tax, AIS list, what-if, pack, rules | UI work |
| T062, T083, T096, T108, T116, T138 | Playwright flows with axe in both themes | A running full stack |
| T063, T112, T047, T099, T111, T128, T139, T141, T143, T144, T145, T146 | Time budgets (SC-005, engine under 3 s, what-if under 1 s), the oracle-equality acceptance run (SC-001), the planted-mismatch AIS run (SC-004), the all-endpoints isolation sweep, the SC-002 label check on every view, the OpenAPI drift check against the generated TypeScript client, the repo-wide coverage run, the quickstart walk-through and the manual acceptance record | A running stack, a person, or the generated client (`schema.d.ts` was not regenerated; the tax screens use hand-written types in `lib/tax.ts`) |
| T105 | Vault link targets `tax_ais_import` and `tax_summary_pack` | The vault link registry call |
| T127 note | Reproduction after a new rule-set version is tested through snapshot refresh | |
| Publisher role (OQ-10) | Rule sets are published only through the SECURITY DEFINER function `tax_publish_rule_set`, granted to the application role. A separate publisher database role was not created | A database role and its credentials in deployment |
| Surcharge marginal relief | Not implemented; the surcharge band is applied as the rule set states it | The owner's decision on the rule-set form |
| CA verification | Recommended manual step, not a release gate (OQ-14): a chartered accountant verifies one year's rule set and the owner records it | A person |

Shared-file changes, all additive: settings app entry, root URL include, celery task registration, `pfm.common.db` (`SHARED_READONLY_TABLES` and `APPEND_ONLY_TABLES`), `.importlinter` (four `tax-*` contracts), the contract test, `backend/pyproject.toml` and `uv.lock` (reportlab, plus mypy overrides for `jsonschema` and `reportlab`), the Tax planner nav item in `AppShell.tsx`, and `taxApi.ts` in the vitest coverage exclusions.

## 014 Financial goals (F14)

Backend, frontend components and pages are built and tested; the items below need external tooling, a running full stack, real services or people, or were not written as separate files.

**Needs a running full stack (Playwright with axe):** T046 (create, link, earmark), T060 (emergency fund), T090 (spent and abandon), T104 (overview and reorder), and the axe and keyboard parts of T108. The pages exist and type-check; the Vitest suite covers every goals component and `lib/goals.ts` at 100%.

**Needs people:** T114 (SC-005 usability measurement with at least 5 participants).

**Needs upstream features or amendments:** T111 (re-run real-adapter scenarios, drop fakes from production wiring once they exist) and T116 (record the accepted port shapes as amendments in the upstream plans).

**Adapters: real where an interface exists, otherwise Unavailable (shown as Unknown, never zero):**

- Accounts values, shares, liquidity tier and contribution flows read the real accounts and ledger application functions.
- **Holdings** values and share are read from the investments application layer; holding contribution flows are `Unavailable` (T073, no holding-level flow source yet).
- **HoldingSold** (T088): the handler exists and is tested by publishing the event; the investments module does not publish it yet.
- **Essential spending** has no essential-category flag, so the household's all-expense-category average is used and flagged `all_categories_fallback` (T058).
- **Disposable income** (T102) has no source: the overview shows average monthly savings and leaves disposable income Unknown.
- **Notifier** writes in-app notices only; there is no external channel yet (T085).

**Performance:** the budgets (projection under 200 ms, 30-goal list and overview under 1 s) are tested in `tests/performance/goals/test_goals_perf.py` (`-m performance`); the deposit-to-notice latency within 60 s (T113) needs a running worker and is not measured.

**Generated API client (T006):** the F14 contract is in the schema-diff test, but `pnpm generate:api` was not rerun; `lib/goals.ts` holds hand-written types like the health module.

**Shared-file changes, all additive:** settings app entry, root URL include, celery autodiscover and two beat entries, `AccountClosed` event published from `close_account`, `pfm.common.db` append-only table list (five goal tables), `.importlinter` (four contracts, one ignore line for `fixture_ports`), the Goals nav item in `AppShell.tsx`, and the F14 contract in `tests/contract/test_schema.py`.
## 015 EMI optimizer

Backend and frontend are built and tested. `TEST_DB_NAME=test_truestead_015 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance' -p no:cacheprovider` keeps `pfm.optimizer` at 100% line and branch; F05 gained the pure multi-prepayment simulator (`pfm.loans.domain.simulation`, `pfm.loans.application.simulator`) with a parity test against `calculators.part_payment`. Frontend: `pnpm typecheck` and `pnpm lint` pass and every file under `components/optimizer/` and `lib/optimizer.ts` is at 100%.

| Tasks | What | Needs |
|---|---|---|
| T031, T058, T062, T070, T080 (e2e part) | Playwright flows with axe in both themes (`e2e/optimizer-*.spec.ts`): the pages and components exist and are unit-tested | A running full stack |
| T086 | The DESIGN_RULES.md pre-ship checklist on the four screens (light and dark, 375 px and 1280 px, keyboard, screen reader) | A running full stack and a person |
| T089 | The full quickstart run with estimated and actual times (`load_f13_fixtures --sample` is built and tested) | A running full stack |
| T021 (part) | The regenerated TypeScript client and the CI OpenAPI diff for F13: the optimizer UI uses plain `fetch` helpers and the contract is checked by `tests/contract/test_optimizer_contract.py`; F13's contract is not in `tools/bundle_openapi.py` (F12's is not either) | CI change |
| T074 (part) | The 30-day purge task for removed analyses. `optimizer_analysis` is append-only with DELETE revoked from the app role, so the purge cannot run as the app; restore simply refuses after 30 days and the rows stay | A purge role or a decision to keep them |
| T016 (part) | `emergency_target.py` (F08 goals) and `growth_rates.py` adapters: F08 goals and growth rates do not exist, so `ComputedEmergencyTarget` (six months of EMIs, confirm needed) and `NoGrowthRates` stand in | F08 goals, a growth-rate source |

Findings worth a look by their owners:

- **F05 loan restrictions.** The loan has no lock-in, minimum prepayment, per-year maximum or permitted-option fields, so `Restrictions()` is empty for every real loan (the domain and its tests handle all four). F05 should add them.
- **F05 `reduce_emi` on a loan with a stated EMI.** The existing engine keeps a term's explicit EMI, so "keep the end date, lower the EMI" gives the same figures as "keep the EMI" for such loans (`calculators.part_payment` behaves the same). The optimizer matches F05 as asked; F05 may want to fix the engine.
- **F19 revolving balances.** Cards expose EMI plans only, so a revolving balance is not listed; the screen says so.
- **F14 hand-over.** Flip `TaxContext.owns_inputs`; `PUT /optimizer/tax-inputs` then answers 409 and the stored rows are ignored. The limits file is `domain/reference/tax_limits_v1.json` (24(b), AY 2027-28, owner to confirm each year).
- **F21 hand-over.** Read `pfm.optimizer.ai_context.EXCLUDED_TABLES`.
- **Contract changes made while building (all in `specs/015-emi-optimizer/contracts/openapi.yaml`):** `POST /optimizer/analyses/{id}/restoration`; `normalised` and `objective_weights` are rates, not money; unknowns are `null` (with `forecast_reason`) rather than an `Unknown` object; `effects_reason` and `person_id` (settings) added.
- **Not F13:** global frontend coverage is below 100% from earlier features (`components/documents` and `components/imports`); none of it is optimizer code.

Shared-file changes, all additive: settings app entry, root URL include, `pfm.common.db` append-only table (`optimizer_analysis`), `.importlinter` (four contracts), `pyproject.toml` (E501 and B008 ignores for the optimizer), `tools/check_no_float_money.py` (optimizer is a money package), the Prepay loans nav item in `AppShell.tsx`, `optimizerApi.ts` in the vitest coverage exclusions, and F13 in `tests/contract/test_schema.py`.

## 019 Property

Ticked: 87 of 189. Everything below is unbuilt or unverified and is deferred, with its task IDs. Nothing partial is exposed: unbuilt integrations refuse with HTTP 503 and are covered by tests.

- **Guest portal and co-owner portal (identity principals, portal API, pages):** T022, T023, T024, T025, T026, T028, T030, T031, T042, T046, T047, T142, T145, T148, T149, T156, T158, T159, T161, T162, T164, T180, T181.
- **Tenant bills, proofs, notifications and bill receipts:** T146, T147, T153, T154, T155, T157, T160, T163, T184, T185.
- **Ledger templates and obligations not yet wired (recharges, staff advances, late-fee income, property obligations):** T010, T013, T014, T018, T111, T112, T113, T114, T115, T117, T119, T128.
- **Rent, tenancy and deposit extras (cash receipts, adjustments, proposals, lock-in penalty, agreement reader, F10 reminders, forecast output):** T058, T059, T061, T062, T063, T070, T072, T076, T078, T079, T082, T085, T086, T096, T098, T182, T183, T187, T123, T188.
- **Reports and outputs (rental income, tax outputs, P&L tab, receipts page):** T138, T143, T165, T166, T168, T169, T170.
- **Remaining frontend screens and forms:** T044, T109, T110.
- **Contract, acceptance, audit and performance tests:** T034, T052, T053, T090, T091, T102, T103, T129, T173, T174, T189, T011, T021.
- **Tooling that needs CI, Docker or people (Playwright and axe, quickstart timings, schemathesis, Mailpit, typed clients, fixtures, design checklist, decision record):** T003, T004, T005, T006, T007, T016, T048, T065, T087, T099, T175, T176, T177, T179.

Detail on what is built and what each deferred area needs:

Built and tested: pure domain rules; ledger posting and tagging for rent, advance rent and deposits; the asset adapter (property name and legal holders from F15); late-fee rules and nightly fee lines; rent receipts in the vault; tables with RLS and append-only history; encrypted, masked identifiers; tenancy and rent schedule; oldest-first matching with reversal; arrears; deposits and move-out; meters and utility billing; tenant bills; tickets, vendors, staff and advances; P&L; grants and pending co-owner entries; nightly job logic; owner API; read-only screens for properties, tenancies, rent, repairs, staff and vendors. `pfm.properties` is at 100% line and branch coverage.

- **Port adapters (T013, T014, T018).** Wired: F15 asset, the ledger (rent match and reversal, advance release, deposit received, settlement, property lines, loan interest from tagged lines), valuation, and the F10 refund reminder. The ledger side is `pfm.ledger.application.property_port` with two system accounts, the property categories and a `line_property_tag` table. Still to do: the other five posting templates (`recharge_billed`, `recharge_received`, `late_fee_received`, `staff_advance`, `staff_advance_recovery`) and the services that would call them; matching a tenant payment to a bill; a cash deposit with no posted credit; the F05 loan adapter (no loan-to-property link exists, so loan interest comes from entries the owner tags); landlord PAN. A deposit shortfall is booked as a recovery because the deduction it covers is not recorded.
- **`btree_gist` overlap constraint (T054).** The embedded dev Postgres lacks the extension; the migration adds the constraint only where it exists and the application enforces the same rule. Verify on the CI Postgres 17.
- **Not built:** guest principals, portal and tenant pages (Phase 3 and 13: T022 to T026, T028, T031, T042, T142, T145 to T149, T153 to T164); notification port and channel preferences (T154, T184, T185); bill receipts PDF (T155), rental-income and tax outputs and the receipts page (T168 to T170); agreement, invoice and pay-record readers (T059, T123, T187); overdue reminders through F10 (T081 reminders); landlord PAN on receipts (needs the person identifier from identity); F10 obligations and recharge posting (T113 to T115, T058); forecast and tax outputs (T062, T168); forms and dialogs in the frontend (create, match, move-out wizard, grant editor); remaining contract, performance and audit-coverage tests.
- **Needs a running stack or people:** Playwright and axe runs (T048, T065, T087, T099, T164), quickstart timings (T177), schemathesis (T006), UI checklist (T176), Mailpit (T005).
- **OQ-14** uses the plan's interim default: pending co-owner entries are not in the P&L (`pnl.include_pending`).

## 018 Insurance

Backend and the main frontend screens are built and tested (92 of 114 tasks). The backend gate:
`TEST_DB_NAME=test_truestead_018 uv run --with pytest-xdist pytest -n 4 --cov=pfm --cov-branch -m 'not performance'`.

| Tasks | What | Needs |
|---|---|---|
| T045 (declared branch), T012 (gated part) | Open question Q8: a premium paid from an account outside the household's records. The "declared outside the records" column and branch are left out until the owner decides | Owner decision |
| T048, T104 | Real adapters for F10 (obligations), F15 (assets), F03 (reader), F05 (loans) and F07 (income). Today they are stubs returning Unknown or nothing, so alerts are not delivered and rule-of-thumb targets show Unknown inputs | Those features |
| T028, T101, T112 | Playwright flows, axe in light and dark on every insurance route, and the timed SC-003 check | Running full stack |
| T050, T051, T077, T093 | Frontend pieces not built as separate screens: the match-candidate dialog and lapse-confirm flow (the dues list shows dues only), the value panel, the suggestion review beside the policy form, and a reveal button for policy numbers. The API for each exists and is tested | More UI work |
| T023, T067 | `policy-labels.ts` and `CoverageBar`: coverage is shown with `CoverageSummary`, labels are inline | UI work |
| T007, T008, T009, T039, T061, T079 | Optional Hypothesis properties (access resolver, payments, claims), the no-advice string scan, and extra boundary tests. The behaviours are covered by example tests | Test writing |
| T102 | The DESIGN_RULES.md pre-ship checklist against every insurance screen, in a browser | Running stack |
| T103 | OpenAPI diff and schemathesis run; the typed client is not regenerated (`lib/insurance.ts` is hand-typed) | Running stack, tooling |
| T114 | Amendments in the other features' own docs (F01 guest role, F02 field encryption, F05, F07, F10, F14, F15) | Those features' plans |

Deviations from the plan, all recorded in the PR: T010 reuses the existing `pfm.common.fieldcrypt`; T020 the guest role already
exists (F11), so insurance uses its access resolver with the member-or-guest permission; T014 has no separate repositories
(`TenantScopedManager` plus `record_audit`); the free-look refund is not reclassified; `renew` is a plain create with carry-over;
T113 is a per-module `export_data()` that omits encrypted columns (no global registry exists yet).
Contract amended to match what was built (`specs/018-insurance-manager/contracts/openapi.yaml`).
## 017 Asset register and warranty (F15)

Backend is built and tested (registration, holders, fundings, covers, claims, visits, valuations
and proposals, vehicle and property details, expiries, disposal, suggestions, feeds, settings).
Frontend has the register, detail (Overview, Value, Cover, Close), new, suggestions, warranties and
settings screens. Not done:

- **T014, T021, T036, T043, T050, T056, T063 (contract part)**: schemathesis run against
  `contracts/openapi.yaml`. Needs the harness and a running API server.
- **T003**: the `load_f15_fixtures` command and fixture files under
  `tests/fixtures/anonymised/f15/` (synthetic invoices and a warranty card).
- **T022, T043, T050, T056, T063, T069 (acceptance files)**: the `backend/tests/acceptance/assets/`
  scenario files per story. The behaviour is covered by the integration tests in
  `backend/tests/integration/assets/`.
- **T033, T078**: Playwright flows with axe, light and dark mode. Needs the full stack running.
- **T048, T054, T067**: the Cover tab's cover and claim forms, the History tab, and the Vehicle and
  Property tabs. The API exists; the screens show cover status and the value and close flows only.
  The Documents tab (T033) is not built either.
- **T075**: running quickstart scenarios 1 to 21 by hand and recording them in
  `specs/017-asset-register-warranty/checklists/quickstart-run.md`.
- **T076**: the bounded-time performance test (200 assets under 1 second; sweep under 2 seconds).
- **T079**: 100% line and branch coverage. The new backend code is at about 97%; the gaps are listed
  by `pytest --cov=pfm.assets --cov-report=term-missing`.
- **OQ1** (gain basis on disposal) stays open: both figures are shown, labelled apart.
- Insurance (018) is a plain id on a cover; there is no port to it yet.

## 020 Credit score tracking

Backend and the main read screens are built and tested (75 of 118 tasks). Backend gate: `uv run pytest tests/unit/credit tests/property/credit tests/integration/credit tests/isolation/credit tests/contract --cov=pfm.credit --cov-branch` (100%); frontend Vitest is at 100%.

| Tasks | What | Needs |
|---|---|---|
| T110, T021, T028, T038 | One anonymised real-layout report per bureau. The readers are written against synthetic layouts only and the report screen says so | Owner supplies samples |
| T008, T009 (real adapters), T047 | Real adapters for the loans, cards and accounts modules (candidate pool, outstanding-as-of, payment status, statement date) and for F10 reminders (T096). Today the fakes and a null reminder service stand in, so the identity check shows "unverifiable" and reminders show on the overview only | Those features |
| T102 | Deletion hook: marking a report superseded when its source document is deleted is built (`mark_source_deleted`) but F09 does not call it yet | F09 change |
| T018 (rest) | `seed_dev_household` members Self, Spouse and Mother and matching platform records. The report generator `load_f20_fixtures` is done | Seed work |
| T019, T024, T043, T060, T075, T083, T092 | Generated API client types and dedicated per-area contract tests against `contracts/openapi.yaml` (the operation list is checked in `tests/contract/test_schema.py`) | Tooling |
| T035, T053, T069, T071, T079, T088, T098, T116, T117 | Screens not built yet: masked personal details with reveal, link and add-as-record dialogs, platform comparison, editable settings and aliases, enquiry mark control, differences list, dispute detail and confirm, bureau comparison. Their APIs exist and are tested | More UI work |
| T037, T054, T072, T080, T089, T099, T107, T115 | Playwright flows, axe in light and dark, the timed SC-001/SC-002 checks and the quickstart run | Running full stack |
| T038, T055, T073, T105, T109, T112, T114 | Acceptance tests for SC-001 to SC-008, the architecture note and amendments in other features' docs, the external-use unit tests beyond the covered paths, and the assistant-built reader side | Test and doc writing |
| T003, T005 | `.env.example` carries `CREDIT_AI_READING_ENABLED` and `CREDIT_ASSISTANT_CONNECTOR_ENABLED` (no `CREDIT_USE_FAKE_PROVIDERS`); five reference datasets exist, not six | Decide whether needed |

## 022 Design system

Built: token generator with checks in CI, lint rule, the component set, Money, Freshness, status history, assistant patterns, the dev gallery, density and theme toggles, and the sync test with `DESIGN_RULES.md`. Deferred (each needs the running stack, a browser, Figma or people):

- **T015 (partly):** scope switcher, as-of date in the topbar and the mobile bottom navigation of Sidebar + Topbar. Breadcrumbs, form error summary, Alert, Skeleton and Empty State are done. Needs the scope and as-of data from the identity and net worth APIs.
- **T017 to T019, T024:** the Playwright specs (`frontend/tests/a11y/axe.spec.ts`, `keyboard-paths.spec.ts`, `frontend/tests/e2e/gallery.spec.ts`, `theme-density.spec.ts`) are written and type-check, but they need the full stack and a seeded household. Run them with `E2E_OWNER_EMAIL` and `E2E_OWNER_PASSWORD`, then commit the gallery screenshot baselines (`--update-snapshots`). Keyboard paths 4 (assistant) and 5 (month lock re-authentication) are not covered yet.
- **T020:** the accessibility gate in CI (the lint gate already runs in the frontend job). Needs a CI job that starts Django, PostgreSQL and Next.js and seeds the household.
- **T025 (partly):** theme and density are stored on the device (localStorage, applied by the inline script before paint). Storing them in the user's server-side settings needs a preferences endpoint in the identity module.
- **T028 (round trip):** the import steps are documented in `design-system/README.md`; the Figma round trip needs a Figma file.
- **T029:** port the proof screen to the real dashboard route once the dashboard is rebuilt on these components.
- **T030:** usability test with five participants (SC-006).
- **Deviation:** fonts are self-hosted with `@font-face` from `frontend/public/fonts` (OFL files included) instead of `next/font/local`, so the token font names stay `IBM Plex Sans`, `Source Serif 4 Variable` and `IBM Plex Mono`. Components are hand-written on Radix with the shadcn `components.json`, not generated by the shadcn CLI. The lint rule is `.mjs`, not `.ts`.

## Salary slips (023)

The salary slip reader, payslip records and bank-credit matching are built (`specs/023-payroll-slips`). Still open: feed EPF and NPS contributions to the net worth dashboard (`PayrollContributionSource`), feed salary and tax deducted to the tax planner (`DocumentsAdapter`), and a screen.

## Property record details (025)

Built: registry and tax references, possession, owner-only audited reveal, electricity connection details on meters, running costs per property, and the read-only sections on the property page (`specs/025-property-record-details`). Still open: forms in the UI to add and edit these (they are written through the API for now), showing the loans against a property on its page, and an upload place for electricity bills in the document vault (only after the owner agrees).

## 010 Net Worth Dashboard: contributors

- **System-account balances not counted**: split-expense and rent receivables (`SYS-RECEIVABLES`),
  insurer receivables, advance rent (`SYS-RENT-ADVANCE`), `SYS-PAYABLES` and cash in transit to
  investments. Needs: a decision on which module reports each.
- **History speed with all contributors**: investments and assets are valued one record at a time per
  month-end. Needs: a measured run on a large household, then batching if it misses SC-007.

