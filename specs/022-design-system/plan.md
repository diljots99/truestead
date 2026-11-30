# Implementation Plan: Truestead Design System

**Branch**: `022-design-system` (spec directory; no git branch created) | **Date**: 2026-12-01 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/022-design-system/spec.md`

## Summary

Make the design work in `design-system/` and `docs/brand/` enforceable:
- move the token generator into the repository and run it in CI;
- install and theme the shadcn/ui components;
- build Truestead's own Money, FactStatusBadge and Freshness components;
- add a dev-only component gallery;
- add lint and automated accessibility gates.

The design decisions are already made. See
[brand guidelines](../../docs/brand/brand-guidelines.md),
[components](../../design-system/components.md), [patterns](../../design-system/patterns.md),
[accessibility](../../design-system/accessibility.md) and
[research](../../docs/research/ai-ui-research.md).

## Technical Context

**Language/Version**: TypeScript 5 (`strict`), Node 22 LTS; Python 3.13 for the token generator

**Primary Dependencies**:
- **Next.js 16 and React 19.**
- **Tailwind CSS v4:** CSS-first `@theme`.
- **shadcn/ui and Radix primitives.**
- **lucide-react:** icons.
- **decimal.js:** money.
- **Fonts:** self-hosted through `next/font/local`. IBM Plex Sans, Source Serif 4 and IBM Plex
  Mono are all under the OFL.

**Storage**: N/A (the user's theme and density preferences are stored by the identity module's user
settings)

**Testing**:
- **Vitest + Testing Library:** components.
- **Playwright + @axe-core/playwright:** accessibility, in both themes.
- **Playwright screenshots:** visual regression of the gallery.
- **pytest:** the token generator, including the contrast and reference checks.

**Target Platform**: Modern browsers; mobile-friendly PWA

**Project Type**: Web application (frontend part of the existing monorepo)

**Performance Goals**:
- No theme flash. A blocking inline script under 1 KB sets `data-theme` before paint.
- Font files are subset to Latin plus ₹. Plex Sans Devanagari loads only when needed.

**Constraints**:
- Tokens only (FR-007).
- WCAG 2.2 AA.
- No third-party runtime requests for fonts or icons (constitution X).

**Scale/Scope**: 25 core components + 3 Truestead components + 8 assistant patterns; about 50 screens
across 21 features will consume them

## Constitution Check

| Principle | How this feature complies | Result |
|---|---|---|
| I. Single source of truth | Money shows "Unknown" instead of ₹0.00; freshness and unknowns are visible components | Pass |
| II. Facts provable | FactStatusBadge makes Verified, Derived, Inferred and Unknown visible everywhere | Pass |
| III. Evidence-first | No effect | N/A |
| IV. Categorise everything | Combobox and the triage pattern support the 3-second target | Pass |
| V. Works, easy to use | Plain-language microcopy; accounting detail one click away; usability test (SC-006) | Pass |
| VI. Guidance never acts | Assistant and suggestion patterns are labelled and read-only; banned pattern in `DESIGN_RULES.md` | Pass |
| VII. Modular monolith | Design system lives in `design-system/` and `frontend/src/components/ui`; no business logic in components | Pass |
| VIII. API-first | Components consume generated API types; money arrives as decimal strings | Pass |
| IX. Test-proven | Component tests, axe gate, contrast gate, generator tests; coverage gate applies | Pass |
| X. Security and privacy | Self-hosted fonts and icons; no third-party runtime calls; minimal notification copy | Pass |
| XI. Multi-tenancy ready | Preferences stored per user within the tenant | Pass |
| XII. UI & Brand Consistency (constitution 1.6.0) | This feature implements it | Pass |

**Gate result**: Pass. No violations.

## Project Structure

### Documentation (this feature)

```text
specs/022-design-system/
├── spec.md
├── plan.md          # This file
└── tasks.md
```

### Source Code (repository root)

```text
design-system/
├── tokens/
│   ├── tokens.json            # source of truth (DTCG 2025.10)
│   ├── theme.css              # generated
│   ├── tailwind.css           # generated (Tailwind v4 @theme)
│   └── figma-variables.json   # generated
├── tools/
│   └── build_tokens.py        # generator + reference, layering and contrast checks (moved in by T004)
├── components.md · patterns.md · accessibility.md
└── examples/dashboard.html    # standalone proof screen

frontend/
├── src/app/(dev)/design-system/   # gallery, excluded from production
├── src/components/ui/             # shadcn/ui components, token-themed
├── src/components/truestead/      # Money, FactStatusBadge, Freshness, assistant patterns
├── src/lib/format/money.ts        # Indian grouping, signs, screen-reader text
├── src/styles/globals.css         # @import design-system/tokens/tailwind.css
└── tests/{unit,e2e,a11y}/
DESIGN_RULES.md
```

**Structure Decision**:
- Tokens and documentation stay in `design-system/`, outside the app, so agents, Figma and future
  clients share them.
- Implementations live in `frontend/`, following the F01 plan's layout.

## Adoption in existing specs (suggested one-line additions; not applied)

| Spec | Suggested addition |
|---|---|
| `specs/001-ledger-core/plan.md` | Constitution Check row: "XII: record, entry, trial-balance and review screens use design-system components and tokens; Playwright runs axe." T037/T048/T057/T062 cite `DESIGN_RULES.md` |
| `specs/002-account-management/spec.md` | FR: "Coverage map uses icon + label per month (Missing, Partial, Complete), not colour alone." |
| `specs/003-document-vault/spec.md` | FR: "Document viewer and search results follow `design-system/patterns.md`; right-to-left text renders with logical properties." |
| `specs/004-statement-ingestion/spec.md` | FR: "Verification steps use the stepper and 'nothing was posted' Alert pattern." |
| `specs/005-categorisation-budgets/spec.md` | FR: "Triage uses the keyboard-first triage pattern (J/K, 1–9, Enter) from `design-system/patterns.md` §5." |
| `specs/006-credit-cards/spec.md` | FR: "Utilisation shown as a figure plus a labelled band, never colour alone." |
| `specs/007-loan-management/spec.md` | FR: "Schedules use the Table component with money columns and fact-status badges." |
| `specs/008-bills-obligations/spec.md` | FR: "Due states (Overdue, Due soon, Paid · matched) use icon + text badges." |
| `specs/009-investment-portfolio/spec.md` | FR: "Allocation charts use the validated chart palette (max 5 series) with a table view." |
| `specs/010-net-worth-dashboard/spec.md` | FR: "Dashboard follows the template in `design-system/patterns.md` §1 and the proof screen." |
| `specs/011-financial-reports/spec.md` | FR: "On-screen reports use design-system tables; exports follow brand typography." |
| `specs/012-cash-flow-forecast/spec.md` | FR: "Forecast figures carry the 'Estimate' label and ranges per the voice rules." |
| `specs/013-financial-health-score/spec.md` | FR: "Score bands use icon + label; components and weights shown in a Table." |
| `specs/014-financial-goals/spec.md` | FR: "Progress shown as a number and a labelled bar; projections labelled 'Estimate'." |
| `specs/015-emi-optimizer/spec.md` | FR: "Strategy comparison uses Table + chart with table view; assumptions in an Alert." |
| `specs/016-tax-planner/spec.md` | FR: "Regime comparison names the assessment year and is labelled 'Estimate' in the UI." |
| `specs/017-asset-register-warranty/spec.md` | FR: "Warranty expiry uses due-state badges like F10." |
| `specs/018-insurance-manager/spec.md` | FR: "Coverage gaps shown as facts with fact-status badges, not alarm colours." |
| `specs/019-property-management/spec.md` | FR: "Tenant page uses the standalone tenant template; branding decision recorded." |
| `specs/020-credit-score-tracking/spec.md` | FR: "Score history chart uses the validated palette and a table view; no red/green-only cues." |
| `specs/021-ai-financial-assistant/spec.md` | FR: "Answers use the AI-native patterns in `design-system/components.md`." |

## Complexity Tracking

No violations to justify.
