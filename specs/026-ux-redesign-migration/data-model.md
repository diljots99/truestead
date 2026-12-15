# Data model (client-side only)

No database change. Types live in `frontend/src/lib/nav/`.

- **Place**: `id` (home, review, transactions, accounts, bills, payments, property, plan, wealth, records, people, settings), `label`, `icon`, `tabs: Tab[]`.
- **Tab**: `id`, `label`, `href`.
- **ScreenEntry**: `pattern` (App Router path such as `/accounts/[id]`), `place`, `tab?`, `status` (`moved` | `laid-out` | `waiting-backend` | `coming-soon`). Exactly one entry per `page.tsx`.
- **UxFlag**: cookie `ts-ux`, value `new`; absent means old design.
- **ReviewItem** (P3, view model only): `kind` (`uncategorised` | `transfer` | `statement`), `id`, `date`, `amount`, `label`, source href; built from existing triage, transfer and coverage endpoints.
- **UndoEntry** (P2, in memory): `label`, `undo(): Promise<void>`, expires after 8 s.

Rules: every route has exactly one place (FR-003/004); "Coming soon" entries never link to a working-looking page (FR-013).
