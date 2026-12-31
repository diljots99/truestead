# Implementation Plan: Migrate the app to the redesign prototype

**Branch**: `feat/026-ux-redesign-implement` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

## Summary

Rebuild the app frame (12 places, current-page marker, phone bottom bar, find-anything, stacked tables) as a second
shell chosen by one per-person switch that defaults off. Every existing route keeps its address and keeps working: the new
shell wraps the same pages, and a typed screen map says which place each route belongs to (for the marker, the section tabs
and the coverage check). Later phases restructure account pages, merge the review queue, add shared list filters and undo,
and group Bills, Wealth and Records. Backend gaps (see spec) are separate features.

## Technical Context

**Language/Version**: TypeScript 5 / Next.js (App Router, the version in `frontend/package.json`; read `node_modules/next/dist/docs` before use) and React; Python 3.12 / Django for the switch only.
**Primary Dependencies**: existing: Tailwind tokens, lucide-react, `components/ui` (Tabs, DataTable, Toast, Combobox, Overlays). No new runtime dependency (the palette is built on the existing `Overlays` dialog).
**Storage**: the switch is a cookie `ts-ux` (`new`/absent), set by a Next route handler from Settings. No database change in this feature (decision D1).
**Testing**: Vitest + Testing Library (unit), Playwright axe and keyboard specs in `frontend/tests/a11y`, a screen-coverage unit test over `src/app/**/page.tsx`.
**Target Platform**: web, 320 px to 1920 px, light and dark, compact density.
**Project Type**: web application (frontend only here).
**Performance Goals**: palette opens under 100 ms; no extra request per navigation; find-anything queries debounced 200 ms.
**Constraints**: flag off means byte-for-byte today's shell; tokens only (`DESIGN_RULES.md`); no real data in tests.
**Scale/Scope**: 140 routes, 12 places, about 60 section tabs.

## Constitution Check

| Principle | Result |
|---|---|
| I, II Facts and accuracy | Pass: no change to ledger or amounts. FR-012 incomplete-total notes are display only. |
| V Must work, easy to use | Pass: flag gives a one-load rollback; old URLs never change. |
| VII Modular monolith | Pass: frontend-only; the cookie route is a thin BFF handler. |
| VIII API-first | Pass: no new business logic client-side. Find-anything uses existing list endpoints. |
| IX Test-proven | Planned: unit, coverage, axe and keyboard tests per phase. |
| X Security | Pass: no new data access; guests keep server-side limits (FR-018 out). |
| XII UI consistency | Pass: reuse components and tokens, plain words. |

No violations. Re-checked after design: unchanged.

## Design decisions

- **D1 Switch** (US2): cookie `ts-ux=new`, read by the root layout (`cookies()`), passed to `ShellGate`. Per browser, so per person on their device; a server-side per-user setting can replace it later without changing callers (one `getUxFlag()` function). Toggle lives in Settings > Appearance and in the new shell's More menu for turning off.
- **D2 Screen map** (FR-003/004): `frontend/src/lib/nav/screenMap.ts` holds the 12 places (id, label, icon, tabs) and an array of `{pattern, place, tab, status}` for all 140 routes, generated from the prototype's MAP and then maintained by hand. `matchPlace(pathname)` resolves dynamic segments. A unit test globs `src/app/**/page.tsx` and fails if a route is unmapped or a map entry has no page.
- **D3 Old URLs**: no redirects; routes are unchanged. "Coming soon" entries (Insights new page, Full picture report, owner/holder/payer, vehicle/appliance logs, Users and access) render a placeholder page under a new `/soon/[slug]` route, only when the flag is on (FR-017/018).
- **D4 Payroll** (FR-016): sidebar keeps Payroll as its own item inside the Accounts place group; Accounts > Payslips tab links to `/payroll`.
- **D5 Shell components** (`components/shell/`): `NavShell` (desktop sidebar of 12), `BottomBar` (Home, Review, Record, Bills, More) with `MorePanel`, `SectionTabs` (tabs from the map with `aria-current="page"`), `CommandPalette` (Ctrl+K, pages from the map plus transactions via `/entries?q=`), `StackedTable` mode in `DataTable` (CSS-only, `data-label` cells) used by both shells so the flag does not gate it.
- **D6 Phases** map to report 17: P1 shell and flag; P2 shared parts (stacked rows, undo toast, filter bar and date presets); P3 account tabs and To review queue; P4 Bills/Wealth/Records grouping and Payments/Property screens needing no backend; P5 refinement (a11y, zoom, dark, compact). Each phase merges as its own commit group and leaves the app working.
- **D7 Incomplete totals** (FR-012): in P1 the Home and Net worth figures show an "Excludes loans, cards and investments" note until the net-worth contributors feature lands.

## Project Structure

### Documentation (this feature)

```text
specs/026-ux-redesign-migration/
├── spec.md  research.md  plan.md  data-model.md  quickstart.md
├── contracts/ui-contracts.md
├── checklists/requirements.md
└── tasks.md   (from /speckit-tasks)
```

### Source Code

```text
frontend/src/
├── lib/nav/            screenMap.ts, matchPlace.ts, uxFlag.ts
├── components/shell/   NavShell, BottomBar, MorePanel, SectionTabs, CommandPalette, ComingSoon
├── components/layout/  ShellGate.tsx (chooses old or new shell), AppShell.tsx (unchanged when flag off)
├── components/ui/table DataTable.tsx (stacked mode)
├── app/api/ux-flag/    route.ts (set/clear cookie)
├── app/soon/[slug]/    page.tsx
└── components/triage, accounts, ledger   (P3)
frontend/tests/unit/nav/, frontend/tests/a11y/
```

**Structure Decision**: frontend-only; backend untouched in this feature.

## Complexity Tracking

None.
