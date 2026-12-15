# Tasks: Migrate the app to the redesign prototype

**Input**: `plan.md`, `spec.md`, `data-model.md`, `contracts/ui-contracts.md`, `research.md`, `quickstart.md`
**Phases map to report 17**: P1 shell and switch, P2 shared parts, P3 primary flows, P4 secondary grouping, P5 refinement. Tests are included because FR-004 and FR-015 require checks.
All paths are under `frontend/` unless stated. Run checks only (typecheck, lint, vitest) in the worktree.

## Phase 1: Setup

- [x] T001 Create folders `src/lib/nav/`, `src/components/shell/`, `tests/unit/nav/` with an `index.ts` barrel in `src/lib/nav/index.ts`
- [x] T002 Read the Next.js docs for `cookies()` and route handlers under `node_modules/next/dist/docs/` and note any API difference at the top of `src/lib/nav/uxFlag.ts`

## Phase 2: Foundational (blocks all stories)

- [x] T003 Define types Place, Tab and ScreenEntry (fields and `status` values per data-model.md `ScreenEntry.status`) in `src/lib/nav/types.ts`
- [x] T004 Write the 12 places with labels, icons and tabs in `src/lib/nav/places.ts` (labels in plain sentence case; `Place.id` values per data-model.md `Place.id`; Record is a button, not a place; Payroll kept as its own item per FR-016)
- [x] T005 Convert the prototype MAP (`UX_RESEARCH_AND_DESIGN/prototype/index.html` line with `const MAP=`) into `src/lib/nav/screenMap.ts`, one entry per `page.tsx`, with the status of each
- [x] T006 [P] Implement `matchPlace(pathname)` per contracts/ui-contracts.md in `src/lib/nav/matchPlace.ts`
- [x] T007 [P] Implement `getUxFlag()` (server, cookie `ts-ux` per data-model.md `UxFlag`) in `src/lib/nav/uxFlag.ts`
- [x] T008 [P] Unit test: every `src/app/**/page.tsx` has a map entry and every entry has a page; every entry has exactly one place; new routes `/soon/[slug]`, `/all-screens` and `/api/*` are mapped or listed as exempt; in `tests/unit/nav/screenMap.test.ts`
- [x] T009 [P] Unit test `matchPlace` for static, dynamic and unknown paths in `tests/unit/nav/matchPlace.test.ts`

## Phase 3: User Story 2 - Switch on, check, switch off (P1)

**Goal**: one per-person switch, off by default. **Test**: quickstart steps 1, 2, 5.

- [x] T010 [US2] Add route handler `POST /api/ux-flag` per contracts (sets or clears cookie, 204) in `src/app/api/ux-flag/route.ts`
- [x] T011 [US2] Read the flag in `src/app/layout.tsx` and pass it to `ShellGate`; with the flag off render the existing `AppShell` unchanged, in `src/components/layout/ShellGate.tsx`
- [x] T012 [P] [US2] Add the switch card (turn on, turn off, plain wording) to Settings, in `src/components/settings/NewDesignSwitch.tsx`, and mount it on the settings page used for appearance
- [x] T013 [US2] Unit test: flag off renders old shell, flag on renders new shell, in `tests/unit/nav/shellGate.test.tsx`

## Phase 4: User Story 1 - Find my way on any device (P1)

**Goal**: 12 places, marker, bottom bar, find-anything. **Test**: quickstart steps 2 to 4.

- [x] T014 [US1] Build `NavShell` (desktop sidebar of 12, `aria-current="page"` from `matchPlace`, topbar with existing alerts, density, theme, Record) in `src/components/shell/NavShell.tsx`
- [x] T015 [P] [US1] Build `SectionTabs` for the place's tabs with `aria-current` in `src/components/shell/SectionTabs.tsx`, shown above page content
- [x] T016 [P] [US1] Build `BottomBar` (Home, Review, Record, Bills, More) shown below 1024 px in `src/components/shell/BottomBar.tsx`
- [x] T017 [US1] Build `MorePanel` listing the other places, switch-off link and sign out, reachable in two taps (SC-001), in `src/components/shell/MorePanel.tsx`
- [x] T018 [US1] Build `CommandPalette` (Ctrl+K, pages from the map, accounts and payees, transactions via `/entries?q=`, keyboard only, per contracts) on `components/ui/Overlays.tsx`, in `src/components/shell/CommandPalette.tsx`
- [x] T019 [P] [US1] Build `ComingSoon` page and route `src/app/soon/[slug]/page.tsx` for Insights page, Full picture report, owner/holder/payer, vehicle and appliance logs, Users and access (FR-017, FR-018); never shown with flag off
- [x] T020 [US1] Wire shell parts into `NavShell` and `ShellGate`; keep skip link and `#content` target
- [ ] T021 [P] [US1] Add "Excludes loans, cards and investments" note beside net worth figures on Home and Net worth (FR-012) in `src/components/networth/` and the home page component
- [x] T022 [P] [US1] Unit tests for NavShell marker, BottomBar items, palette keyboard flow in `tests/unit/nav/shell.test.tsx`
- [ ] T023 [P] [US1] Playwright axe and keyboard spec at 375 and 1280 px with the flag on in `tests/a11y/new-shell.spec.ts`

## Phase 5: User Story 5 - Every old screen still works (P1)

- [x] T024 [US5] Add an "All screens" page (linked from the More panel) listing all map entries grouped by place at `src/app/all-screens/page.tsx`
- [x] T025 [US5] Unit test: each map entry with a static route resolves to a real page and the list page renders every entry, in `tests/unit/nav/allScreens.test.tsx`
- [x] T026 [US5] Document the screen-coverage check (T008 runs under `pnpm test`) in `docs/handoff.md`

**Checkpoint P1**: report to owner; typecheck, lint, vitest green; flag off identical.

## Phase 6: Shared parts (P2 of report 17; blocks US3, US4)

- [x] T027 Add stacked-row mode to `src/components/ui/table/DataTable.tsx` (cards below 640 px with `data-label`, no page-level sideways scroll at 320 px; FR-008) and test in `tests/unit/components/dataTableStacked.test.tsx`
- [x] T028 [P] Add undo support to `src/components/ui/Toast.tsx` (data-model.md `UndoEntry.label` and `UndoEntry.undo`, 8 s expiry, keyboard reachable) with test
- [x] T029 [P] Build shared `ListFilterBar` with search, date presets (this month, last month, this quarter, this financial year, last 12 months, custom) and value filters in `src/components/ui/ListFilterBar.tsx`, using `lib/dates.ts`, with test; cards say when they ignore the filter (FR-010)

## Phase 7: User Story 4 - Account pages open on transactions (P2)

**Test**: quickstart-style check at 1280x800.

- [x] T030 [US4] Restructure `src/app/accounts/[id]/page.tsx` to tabs Transactions (default), Details (holder editor `ShareEditor`, same rules), Statements, UPI ids, using `SectionTabs`/`ui/Tabs`; only with flag on
- [x] T031 [P] [US4] Same tab structure for cards `src/app/cards/[id]/page.tsx` and loans `src/app/loans/[id]/page.tsx`
- [ ] T032 [US4] Component tests that the transactions table renders first and Details holds the editor in `tests/unit/accounts/accountTabs.test.tsx`

## Phase 8: User Story 3 - One To review queue (P2)

- [x] T033 [US3] Build `ReviewQueue` combining uncategorised lines (`components/triage`), transfer proposals and missing statements (`coverage`) with count, single and bulk actions, in `src/components/triage/ReviewQueue.tsx`
- [ ] T034 [US3] Route the Review place to the queue with tabs (Categorise, Transfers, Statements, Rules kept) in `src/app/review/page.tsx` when flag on; old `/triage`, `/transfers`, `/coverage` still work
- [ ] T035 [US3] Use undo toast for categorise actions (FR-009); keep confirm for permanent deletes
- [ ] T036 [P] [US3] Tests: categorise, undo restores, bulk 10 lines in `tests/unit/triage/reviewQueue.test.tsx`

## Phase 9: User Story 6 - Bills, Payments, Property screens needing no new backend (P3)

- [ ] T037 [US6] Group Bills tabs (due, calendar, repeating, subscriptions, alerts) and apply `ListFilterBar` in `src/app/dues`, `src/app/upcoming`
- [x] T038 [P] [US6] Group Wealth and Records places via section tabs and route layouts (map-driven, no route moves)
- [ ] T039 [P] [US6] Property tabs (tenants, rent, deposits, repairs, staff) from existing pages; utilities, meter readings and move-out settlement shown as "not available yet" until a screen feature exists (FR-013)
- [ ] T040 [US6] Payments place (payment covering many bills is deferred to its own feature, spec US6 scenario 1): show "not available yet" with link to bills; separate feature for the payment object (FR-013)

## Phase 10: Polish

- [ ] T044 [P] Inventory every confirm dialog in `src/components`, convert reversible ones to action plus Undo, keep confirms for permanent deletes (FR-009)
- [ ] T045 [P] Apply `ListFilterBar` to Transactions, Entries and Records lists (FR-010)
- [ ] T046 Run the axe and keyboard specs (T023, T042) at each phase checkpoint before starting the next phase (FR-015)

- [ ] T041 [P] Fix audit code items UX-006, UX-008, UX-009, UX-010 where small and flagged-independent, each its own commit
- [ ] T042 [P] Axe and keyboard specs for moved pages, 200% zoom, dark and compact checks in `tests/a11y/`
- [ ] T043 Update `docs/handoff.md`, `docs/roadmap.md` and PR description with done, not done, tested, deferred

## Dependencies

Setup, Foundational -> US2 -> US1 -> US5 (P1 complete) -> Shared parts -> US4 and US3 (parallel, different files) -> US6 -> Polish. MVP = Phases 1 to 5.

## Parallel examples

T006, T007, T008, T009 together; T015, T016, T019, T021 together; T028 and T029 together; T030 with T033.

## Status notes (2026-12-16)

- T027: `DataTable` already stacked rows on phones (`layout="stack"`); no change needed.
- T021: Home already shows a backend-driven "Not yet tracked" line; no static text added.
- Done since: date presets on Transactions and a filter bar on Coming up (T037, T045 in part; other lists not yet), To review count in the menu (T034), undo for bulk categorise (T035, uses the Uncategorised category, so lines return to One at a time), tests for loan tabs, merged queue and bulk undo (T032, T036 in part; no test for the account page itself), Playwright specs written but not run (T023, T042 in part), audit fixes UX-006 (new design only), UX-008, UX-009 (new design only), UX-010 (T041), Property utilities screen (T039 in part).
- Also done: filter bar on card bills due (T037), Undo after deleting a document (T044 in part: the only reversible confirm; other dialogs are impact checks or permanent), account page test (T032), Property deposit and move-out panel (T039).
- Not done: filter bar on the review tabs and Records lists (they already have their own search), a run of the axe and keyboard specs per phase (T046, needs the stack), Payments (own feature).
