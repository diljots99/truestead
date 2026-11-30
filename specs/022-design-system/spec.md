# Feature Specification: Truestead Design System

**Feature Branch**: `022-design-system` (spec directory; no git branch created)

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Turn the Truestead brand guidelines, design tokens, component specs,
patterns and accessibility checklist into a working, enforced design system that every screen (and
every AI agent) builds on."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One source of truth for every visual value (Priority: P1)

A developer or AI agent styling any screen uses Truestead tokens by name. Changing a colour in
`tokens.json` changes it everywhere, in both themes, and nothing in the UI uses a hard-coded value.

**Why this priority**: Without a single source, AI-built screens drift apart immediately; every
other story depends on tokens.

**Independent Test**: Change `semantic.color.action.primary` in `tokens.json`, regenerate, and see
every primary button change in light and dark mode. A lint check fails a file that uses `#12564F`
directly.

**Acceptance Scenarios**:

1. **Given** `tokens.json`, **When** the build runs, **Then** `theme.css`, `tailwind.css` and
   `figma-variables.json` are regenerated, and CI fails if the committed copies are out of date.
2. **Given** a component file containing a hex colour or a Tailwind palette class (such as
   `bg-teal-700`), **When** lint runs, **Then** it fails and names the token to use instead.
3. **Given** a semantic token that references a missing primitive, **When** the build runs,
   **Then** it fails with the token's path.

---

### User Story 2 - Core components with every state (Priority: P1)

A developer building any feature screen picks from a ready set of components (Button, Input, Table,
Dialog and the rest of the inventory), each already themed with tokens and implementing every state.

**Why this priority**: F01's record form, entry view and trial balance need these first; building
them ad hoc in each feature is the main source of inconsistency.

**Independent Test**: Open the component gallery and see each component in each state (default,
hover, focus-visible, active, disabled, loading, error, empty), in both themes and both densities.

**Acceptance Scenarios**:

1. **Given** the gallery, **When** a reviewer tabs through it, **Then** every interactive component
   shows a visible focus ring and works with the keyboard.
2. **Given** the Table component, **When** it has no rows, is loading, or fails, **Then** it shows
   the documented empty, skeleton and error states.

---

### User Story 3 - Accessibility and brand rules checked automatically (Priority: P1)

Every pull request that touches UI is checked for accessibility violations and banned patterns
before it can merge, so an AI agent cannot quietly ship an inaccessible or off-brand screen.

**Why this priority**: AI-generated UI most often fails on accessibility in ways code review misses
(see `docs/research/ai-ui-research.md` §4).

**Independent Test**: Introduce an unlabelled input in the gallery; CI fails with the axe rule name.

**Acceptance Scenarios**:

1. **Given** any page in the gallery or app, **When** the Playwright accessibility run executes in
   light and dark mode, **Then** it reports zero violations, or the PR fails.
2. **Given** a colour pair added to the tokens, **When** the contrast check runs, **Then** every
   listed text pair is ≥ 4.5:1 and every UI pair ≥ 3:1 in both themes, or the build fails.

---

### User Story 4 - Truestead's own components for money and proof (Priority: P2)

Every amount, fact status and freshness note looks and reads the same everywhere: signs, ₹, Indian
grouping, "Unknown" instead of zero, and status as icon plus word.

**Why this priority**: These carry constitution Principles I and II into the UI; F07's dashboard
depends on them.

**Independent Test**: Render Money with +500, −450, 12345678.9 and unknown; check the text, the sign,
the colour and the screen-reader output.

**Acceptance Scenarios**:

1. **Given** −450, **When** rendered, **Then** it shows "−₹450.00" in the outflow colour and screen
   readers hear "minus 450 rupees".
2. **Given** an unknown value, **When** rendered, **Then** it shows "Unknown", never "₹0.00".
3. **Given** a fact status, **When** rendered, **Then** the badge shows its icon and word, and
   opens its history.

---

### User Story 5 - Theme and density follow the user (Priority: P2)

The app follows the operating system's light or dark setting, lets the user override it, and offers
comfortable and compact density, remembered per user.

**Why this priority**: The monthly close and triage need compact density; dark mode is expected to
follow the OS (NN/g).

**Independent Test**: Switch the OS to dark: the app follows. Pick light in the app: it stays light.
Pick compact: table rows become 36 px.

**Acceptance Scenarios**:

1. **Given** no saved preference, **When** the OS is dark, **Then** the app renders dark with no
   flash of light theme on load.
2. **Given** compact density on a touch device, **When** rendered, **Then** hit targets stay at
   least 44 px.

---

### User Story 6 - Assistant patterns (Priority: P3)

When F18 is built, its answers use the documented AI-native patterns: interpretation line, inline
citations, "not in the data", processing-location label and clarifying questions.

**Why this priority**: Needed only when F18 starts; specified now so the patterns stay consistent.

**Independent Test**: Render a sample answer with two citations and a "not in the data" answer in
the gallery.

**Acceptance Scenarios**:

1. **Given** an answer, **When** it contains figures, **Then** each figure is a citation link to its
   computation.

---

### User Story 7 - Designers can work in Figma from the same tokens (Priority: P3)

If a designer joins, they import `figma-variables.json` and get the same semantic variables, with
light and dark modes.

**Why this priority**: Optional; Figma isn't used today.

**Independent Test**: Import the mapping into a Figma file; the semantic collection shows Light and
Dark modes aliasing the primitives.

**Acceptance Scenarios**:

1. **Given** the mapping file, **When** imported, **Then** variable names match the CSS token names
   shown in each variable's code syntax.

### Edge Cases

- A token is renamed: the build must fail on any remaining references, never silently drop them.
- The user's OS switches theme while the app is open: the app updates without a reload.
- Fonts fail to load (offline PWA): fallbacks keep tabular figures (`font-variant-numeric:
  tabular-nums`) and the ₹ sign.
- Right-to-left text (Urdu, Pashto in documents, F09) appears inside an otherwise left-to-right
  page: components use logical CSS properties so mixed direction renders correctly.
- Very large amounts (₹1,00,00,00,000.00) must fit figure cards on a 320 px screen: abbreviate to
  "₹100 Cr", with the exact value in a Tooltip and on the drill-down.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The design system MUST keep a single token source in DTCG 2025.10 format
  (`design-system/tokens/tokens.json`) with primitive, semantic and component layers.
- **FR-002**: Semantic tokens MUST reference primitives and component tokens MUST reference semantic
  tokens; raw values are allowed only in primitives.
- **FR-003**: A build step MUST generate the CSS variables (light, dark, OS-following and
  reduced-motion), the Tailwind v4 theme, and the Figma Variables mapping from the token source; CI
  MUST fail when generated files are stale.
- **FR-004**: CI MUST compute WCAG contrast for every listed token pair in both themes and fail below
  4.5:1 (text) or 3:1 (UI and graphics).
- **FR-005**: The component inventory in `design-system/components.md` MUST be implemented on
  shadcn/ui + Radix, themed only with tokens, with every documented state.
- **FR-006**: A component gallery MUST show every component in every state, theme and density, and
  MUST be excluded from production builds.
- **FR-007**: Lint MUST reject raw colour literals, Tailwind palette classes and arbitrary values in
  UI code outside `design-system/`.
- **FR-008**: Playwright MUST run an automated accessibility scan (axe-core) on the gallery and on
  every app route in light and dark mode; any violation fails CI.
- **FR-009**: Money, FactStatusBadge and Freshness components MUST follow the rules in
  `design-system/components.md` (signs, ₹, Indian grouping, "Unknown", icon + word).
- **FR-010**: The theme MUST follow `prefers-color-scheme` unless the user picks light or dark, MUST
  apply before first paint, and MUST respect `prefers-reduced-motion`.
- **FR-011**: Comfortable and compact densities MUST be available and remembered per user; touch
  targets MUST stay ≥ 44 px on touch devices.
- **FR-012**: Fonts (IBM Plex Sans, Source Serif 4, IBM Plex Mono) MUST be self-hosted, not loaded
  from a third-party CDN at runtime (constitution X: no external sharing).
- **FR-013**: `DESIGN_RULES.md` MUST stay in sync with the component inventory; adding a component
  MUST update it in the same change.
- **FR-014**: The footer and About page MUST credit "Truestead by Diljot Singh" as specified in the
  brand guidelines §8.

### Key Entities

- **Token**: name, layer (primitive / semantic / component), type, light value, dark value
  (semantic colours), description.
- **Component**: name, variants, sizes, states, accessibility contract, tokens used.
- **Pattern**: page template or state rule, linked to the specs that use it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 raw colour or spacing values in UI code outside `design-system/` (lint-enforced).
- **SC-002**: 100% of listed token pairs meet WCAG 2.2 AA contrast in both themes (currently 84 of
  84 checks).
- **SC-003**: 0 axe-core violations across the gallery and all routes, in both themes.
- **SC-004**: Every component in the inventory shows all 8 states in the gallery.
- **SC-005**: A new screen built by an AI agent from `DESIGN_RULES.md` passes the pre-ship checklist
  with at most one review round (measured on the first three F01 screens).
- **SC-006**: In usability testing with 5 participants, at least 90% correctly explain what
  "Inferred" and "Unknown" mean on the dashboard without help.

## Assumptions

- The frontend is Next.js 16 with Tailwind v4 and shadcn/ui, as planned in
  `specs/001-ledger-core/plan.md`; the design system is built after F01's setup tasks (T001, T007)
  create `frontend/`.
- Indian digit grouping applies everywhere money is shown, not only in reports (extends F17).
- The UI language is English for now; layout uses logical properties so localisation and
  right-to-left text can be added later.
- Figma is optional; the tokens in the repository stay the source of truth.
- Constitution Principle XII (UI & Brand Consistency, version 1.6.0, amended 2026-12-01) governs
  this feature; the amendment record is `docs/brand/constitution-amendment.md`.
