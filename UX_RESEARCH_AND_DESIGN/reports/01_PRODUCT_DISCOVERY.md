# Product discovery

**Product.** "One true book for your household's money": a double-entry ledger with plain-language screens for an
Indian household (₹, Indian grouping, UPI). Django + DRF API; Next.js 16 App Router, React 19, Tailwind 4,
Radix; tokens generated from `design-system/tokens/tokens.json`. Session cookie and CSRF; `proxy.ts` redirects
signed-out visitors.

**Roles.** Owner; household member; tenant (separate page, F22); staff page.
**Principles that bind design** (constitution, DESIGN_RULES.md): unknown is never ₹0.00; records are corrected,
not edited; guidance is labelled and never moves money; no real data in examples; WCAG 2.2 AA.

**Surface.** 145 page files under `frontend/src/app`. Shell: `components/layout/AppShell.tsx` (8 nav groups).
**States.** Skeletons through Suspense; section alerts; empty states in `DataTable`.
**Existing tests.** Vitest, Playwright and axe specs under `frontend/tests` (not run in this audit).

**How it was run.** A throwaway PostgreSQL cluster, in-memory document storage, API on port 8100, web on 3100,
seeded with the repository's sample commands. The owner's databases were not opened.
**Not inspected.** Tenant page, staff page, assistant, two-factor step, reminders, real uploads.
