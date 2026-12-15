# Implementation roadmap (nothing here is built)

| Phase | Work | Where | Effort |
|---|---|---|---|
| 1 Critical | debts and investments in net worth, or "Incomplete"; phone navigation; `aria-current`; money-only accounts in Record; sign-in and font fixes | `loans`, `cards`, `investments` apps; `AppShell.tsx`, `RecordForm.tsx`, `SignInForm.tsx`, `lib/auth.ts` | L |
| 2 Shared parts | section tabs, bottom bar, stacked rows in `DataTable`, undo toast | `components/ui` | M |
| 3 Primary flows | To review queue; account tabs | `components/triage`, `ledger`, `accounts` | L |
| 4 Secondary | Bills, Wealth, Records grouping; command palette | shell, route layouts | M |
| 5 Refinement | zoom, screen reader, dark, compact | tests | M |
| 6 Measure | events in `16` | | S |
| 7 Validate | tasks in `15` | | S |

| Prototype part | Existing component | Change | Dependency | Acceptance |
|---|---|---|---|---|
| Sidebar, bottom bar | `AppShell`, `ShellGate` | new config, current path | none | all sections at 375 px |
| Totals cards | `DashboardHome` | include debts, state gaps | net-worth contributors | equals loans plus cards |
| Review queue | `TriageQueue`, `BulkCategorise` | merge; server paging | triage and bulk APIs | one entry point |
| Account tabs | `accounts/[id]/page.tsx`, `ShareEditor` | tabs, dialog | none | table first |
| Palette | new | pages on client; entries through `/entries?q=` | none | keyboard only works |

Server components keep loading data; client components own selection and forms. Keep old URLs and put the new
navigation behind one flag, so rollback is turning it off. Tests: unit per component, axe and keyboard specs in
`frontend/tests/a11y`, one Playwright path per journey.
