---

description: "Task list for the Truestead design system"
---

# Tasks: Truestead Design System

**Input**: Design documents from `specs/022-design-system/` plus `design-system/` and `docs/brand/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md); F01 setup tasks T001 (layout) and T007
(Next.js app) must be done so `frontend/` exists.

**Tests**: Required (constitution Principle IX). Write the test tasks first in each phase and
confirm they fail.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US7 from spec.md

---

## Phase 1: Setup

- [x] T001 Self-host fonts (IBM Plex Sans 400/500/600, Source Serif 4 600, IBM Plex Mono 400; OFL licence files included) and wire them with `next/font/local` in frontend/src/app/fonts.ts and frontend/public/fonts/
- [x] T002 [P] Initialise shadcn/ui for Tailwind v4 in CSS-variables mode (components.json, `src/components/ui`) in frontend/components.json
- [x] T003 [P] Add lucide-react and @axe-core/playwright to frontend/package.json

## Phase 2: Foundational

- [x] T004 Move the token generator into the repository (resolve aliases, layering checks, exports, contrast table) at design-system/tools/build_tokens.py, generating design-system/tokens/theme.css, tailwind.css, figma-variables.json and the standalone preview docs/brand/brand-guidelines.html
- [x] T005 [P] pytest tests for the generator: missing alias fails, semantic raw colour fails, component-to-primitive reference fails, contrast below threshold fails, in design-system/tools/test_build_tokens.py
- [x] T006 Import design-system/tokens/tailwind.css from frontend/src/styles/globals.css and set `html { font-family: var(--font-sans) }`, `font-variant-numeric: tabular-nums` on money
- [x] T007 CI step: run the generator and fail if the generated files differ from the committed ones, in .github/workflows/ci.yml

**Checkpoint**: tokens build, are checked and are available to the app.

---

## Phase 3: User Story 1 - One source of truth (P1) 🎯 MVP

**Goal**: no hard-coded visual values anywhere in UI code.

**Independent Test**: changing one token restyles every use; lint rejects a raw hex.

- [x] T008 [P] [US1] Lint test fixtures: a file with `#12564F`, `bg-teal-700` and `p-[13px]` must fail; a file with `bg-action-primary` must pass, in frontend/tests/unit/lint/no-raw-values.test.ts
- [x] T009 [US1] ESLint rule (or Tailwind plugin check) rejecting raw colour literals, Tailwind palette classes and arbitrary values outside design-system/, in frontend/eslint.config.mjs and frontend/tools/eslint-rules/no-raw-design-values.ts
- [x] T010 [US1] Theme every shadcn variable through the aliases in design-system/tokens/theme.css; remove shadcn's default palette from frontend/src/styles/globals.css

---

## Phase 4: User Story 2 - Core components with every state (P1)

**Goal**: the 25-component inventory, token-themed, every state.

**Independent Test**: the gallery shows every component × state × theme × density.

- [x] T011 [P] [US2] Vitest tests per component for the keyboard contract and state rendering (button loading blocks repeat clicks, input error wiring with aria-describedby, dialog focus trap and return) in frontend/tests/unit/components/
- [x] T012 [US2] Add and theme controls: Button, IconButton, Input (with money variant), Textarea, Select, Combobox, Checkbox, Radio, Switch in frontend/src/components/ui/
- [x] T013 [US2] Add and theme display and overlays: Badge, Avatar, Card, Dialog, Drawer, Toast, Tooltip, Popover, Tabs in frontend/src/components/ui/
- [x] T014 [US2] Build Table with sort (aria-sort), cursor pagination, selection, density, skeleton, empty and error states, and the stacked mobile layout in frontend/src/components/ui/table/
- [ ] T015 [US2] Build Sidebar + Topbar (skip link, scope switcher, as-of date, theme toggle, mobile bottom nav), Breadcrumbs, Form layout (error summary), Alert, Skeleton and Empty State in frontend/src/components/ui/ and frontend/src/components/layout/
- [x] T016 [US2] Dev-only gallery route rendering every component in all 8 states, both themes and both densities; excluded from production builds, in frontend/src/app/(dev)/design-system/page.tsx

---

## Phase 5: User Story 3 - Automated accessibility and brand checks (P1)

**Goal**: inaccessible or off-brand UI cannot merge.

**Independent Test**: an unlabelled input in the gallery fails CI.

- [ ] T017 [P] [US3] Playwright accessibility suite running axe on the gallery and every app route in light and dark mode, zero violations required, in frontend/tests/a11y/axe.spec.ts
- [ ] T018 [P] [US3] Playwright keyboard-path tests for the five paths in design-system/accessibility.md in frontend/tests/a11y/keyboard-paths.spec.ts
- [ ] T019 [P] [US3] Visual-regression screenshots of the gallery (light, dark, compact) in frontend/tests/e2e/gallery.spec.ts
- [ ] T020 [US3] Add the accessibility and lint gates to .github/workflows/ci.yml

---

## Phase 6: User Story 4 - Money and proof components (P2)

**Goal**: amounts, fact status and freshness look and read the same everywhere.

**Independent Test**: Money renders +500, −450, 12345678.9 and Unknown correctly, visually and for
screen readers.

- [x] T021 [P] [US4] Unit tests for money formatting: Indian grouping, U+2212 minus, ₹, two decimals, abbreviations (L, Cr) with exact tooltips, "Unknown", screen-reader text, decimal.js only, in frontend/tests/unit/format/money.test.ts
- [x] T022 [US4] Implement formatMoney and the Money component in frontend/src/lib/format/money.ts and frontend/src/components/truestead/Money.tsx
- [x] T023 [US4] Implement FactStatusBadge (icon + word, status history Popover) and Freshness line (stale over 35 days, per F07 FR-008) in frontend/src/components/truestead/

---

## Phase 7: User Story 5 - Theme and density (P2)

**Goal**: theme follows the OS with an override; density selectable.

**Independent Test**: OS dark → app dark with no flash; override persists; compact rows are 36 px.

- [ ] T024 [P] [US5] Playwright tests: no light flash under emulated dark scheme, override persistence, compact row height, touch targets ≥ 44 px in frontend/tests/e2e/theme-density.spec.ts
- [ ] T025 [US5] Blocking inline theme script (under 1 KB), theme toggle and density setting stored in user settings, in frontend/src/app/layout.tsx and frontend/src/components/layout/ThemeToggle.tsx

---

## Phase 8: User Story 6 - Assistant patterns (P3)

**Goal**: F18 answers use the documented patterns.

**Independent Test**: the gallery renders an answer with an interpretation line, two citations, a
"not in the data" answer and a processing label.

- [x] T026 [P] [US6] Component tests for the conversation log (role="log"), citation links and the polite live region in frontend/tests/unit/assistant/
- [x] T027 [US6] Implement the conversation, interpretation line, inline citation, "not in the data", processing-location label, clarifying question and suggestion-awaiting-confirmation patterns (adapting AI Elements where it fits) in frontend/src/components/truestead/assistant/

---

## Phase 9: User Story 7 - Figma variables (P3)

- [ ] T028 [US7] Document how to import design-system/tokens/figma-variables.json into Figma and verify one round trip in design-system/README.md

---

## Phase 10: Polish & Cross-Cutting

- [ ] T029 Port the proof screen (design-system/examples/dashboard.html) to the real F07 dashboard route once F07 is planned, using only components
- [ ] T030 Usability test with 5 participants on the dashboard and record screens (SC-006); record findings in specs/022-design-system/checklists/usability-round-1.md
- [x] T031 Footer and About page credit "Truestead by Diljot Singh" (FR-014) in frontend/src/components/layout/Footer.tsx
- [x] T032 Keep DESIGN_RULES.md's inventory in sync with frontend/src/components (add a test that lists exported components and compares them with the inventory) in frontend/tests/unit/design-rules-sync.test.ts

---

## Dependencies & Execution Order

- **Phase 1–2** need F01 T001 and T007 (the `frontend/` scaffold).
- **US1** needs Phase 2. **US2** needs US1 (themed primitives). **US3** needs US2 (a gallery to
  scan).
- **US4** needs US2 (Badge, Popover, Tooltip). **US5** needs Phase 2 only.
- **US6** needs US2 and starts with F18. **US7** needs Phase 2 only.
- **Within a story:** tests first, then implementation.

## Parallel Examples

```text
After Phase 2: T008 (US1 lint tests) · T024 (US5 tests) · T028 (US7 docs)
In US2: T011 tests while T012 and T013 proceed in separate files
In US3: T017 · T018 · T019 together
```

## Implementation Strategy

1. **MVP:** Phases 1–3 (tokens enforced), then US2 components needed by F01 (Button, Input,
   Select, Combobox, Card, Table, Dialog, Toast, Form layout).
2. **Then:** US3 gates before more screens are built, so every later F01 screen is checked
   automatically.
3. **Then:** US4 and US5 before F07's dashboard; US6 with F18; US7 only if a designer joins.

## Notes

- No real financial data in the gallery or tests; use the anonymised seed household.
- Never credit AI tools as authors in commits or PRs (see CLAUDE.md).
