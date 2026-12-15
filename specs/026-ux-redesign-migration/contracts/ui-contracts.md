# UI contracts

- `POST /api/ux-flag` body `{ "on": boolean }` sets or clears cookie `ts-ux` (path `/`, SameSite=Lax, 1 year); response 204. Session required.
- `matchPlace(pathname): { place, tab } | null`; dynamic segments match `[x]`. Unknown paths return null and the shell shows no place marker but still renders the page (no dead end).
- `<DataTable stacked>` below 640 px renders each row as a card with `data-label` captions; at and above 640 px unchanged.
- `CommandPalette`: `role="dialog"`, input `role="combobox"` with `aria-activedescendant`; Esc closes; Enter opens; results grouped Pages, Accounts, Payees, Transactions.
- Navigation items carry `aria-current="page"` on the active place and tab.
- Existing API endpoints are used unchanged; no new backend contract.
