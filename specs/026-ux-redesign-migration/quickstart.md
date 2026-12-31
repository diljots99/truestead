# Quickstart (validation)

Run the app from the main checkout, never from a worktree. In the worktree only run checks:

```powershell
cd frontend; pnpm typecheck; pnpm lint; pnpm test
```

1. Flag off: open `/`, `/triage`, `/payroll`: unchanged old shell.
2. Turn on in Settings > Appearance: 12-place sidebar at 1280 px, current place marked; resize to 375 px: bottom bar with More.
3. Press Ctrl+K, type "net": open Net worth with keyboard only.
4. Open an old address with an id (for example `/accounts/<id>`): renders inside the new shell, place Accounts marked.
5. Turn off: old shell returns on next load; data unchanged.
6. `pnpm test -- screenMap` passes (140 of 140 routes mapped); `pnpm exec playwright test tests/a11y` clean on moved pages.
