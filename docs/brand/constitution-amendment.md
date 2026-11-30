# Constitution amendment: Principle XII, UI & Brand Consistency

**Status:** **Applied** 2026-12-01 with the owner's approval (constitution now 1.6.0) · **Date:** 2026-12-01
**Target file:** `.specify/memory/constitution.md` · **Version:** 1.5.0 → **1.6.0** (MINOR: adds a
principle and a CI gate, per the constitution's Governance section)

The three hunks below were applied exactly, and **Version** and **Last Amended** at the bottom of
the constitution were updated.

## Hunk 1: Sync Impact Report (top of file)

```diff
 <!--
+Sync Impact Report (1.6.0)
+- Version change: 1.5.0 → 1.6.0 (MINOR: adds Principle XII UI & Brand Consistency; adds an
+  accessibility and design-token CI gate). Source: design-system work, docs/brand/ (2026-12-01).
+- Principles added: XII UI & Brand Consistency
+- Sections changed: Development Workflow & Quality Gates (new CI gate)
+- Templates requiring updates: none (plans read this file at runtime; each plan's Constitution
+  Check must now cover Principles I–XII)
+- Follow-up: specs with UI reference the design system (list in specs/022-design-system/plan.md)
+
 Sync Impact Report (1.5.0)
```

## Hunk 2: new principle after Principle XI

```diff
 - **Single-tenant first:** the first deployment is single-tenant. No billing, signup or
   tenant-admin features are built until a SaaS spec exists (YAGNI). Only the foundations above are
   mandatory.
 
+### XII. UI & Brand Consistency
+
+Every screen MUST look, read and behave like one product, whoever (or whatever) builds it.
+
+- **Tokens only:** all UI MUST use the Truestead design tokens (`design-system/tokens/tokens.json`
+  and its generated CSS). Hard-coded colours, spacing, radii, shadows or font sizes are not allowed.
+- **Components first:** UI MUST be composed from the Truestead component inventory
+  (`design-system/components.md`). A new component needs a written reason in the plan and MUST
+  specify every state (default, hover, focus-visible, active, disabled, loading, error, empty).
+- **Accessible:** all UI MUST meet WCAG 2.2 Level AA in light and dark mode, verified by the
+  checklist in `design-system/accessibility.md`. Colour MUST never be the only way meaning is
+  conveyed.
+- **Agent rules:** every person and AI agent building UI MUST follow `DESIGN_RULES.md`, including its
+  pre-ship checklist.
+- **Voice:** copy MUST follow the voice and microcopy rules in `docs/brand/brand-guidelines.md`:
+  plain language, exact money formatting, and unknowns shown as unknown (Principle I).
+
 ## Scope of Records
```

## Hunk 3: CI gate

```diff
   - migration checks (reversible, no float money columns);
-  - dependency and secret scanning.
+  - dependency and secret scanning;
+  - UI checks: automated accessibility scan (zero violations) and a lint that rejects
+    raw colour and spacing values outside `design-system/tokens/`.
```

## Effect on existing work

- **F01 plan Constitution Check:** add a row "XII. UI & Brand Consistency: frontend tasks use tokens
  and components; Playwright runs axe". This needs one line in `specs/001-ledger-core/plan.md`, and
  T037 and T048 should cite `DESIGN_RULES.md`. Not applied: see the list in
  `specs/022-design-system/plan.md`.
- **No existing requirement conflicts** with the new principle. Constitution V's "Usable by anyone"
  is made measurable by it.
