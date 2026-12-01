# Coverage exceptions (F01 Ledger Core, T106)

Both gates are at 100% line and branch (checked 2026-12-01):

- Backend: `pytest -m "not performance" --cov --cov-branch` → 353 passed, 3,570 statements and
  662 branches, 100%.
- Frontend: `vitest run --coverage` → 100 passed, 659 statements, 634 branches, 607 lines, 100%.

## `pragma: no cover` in the backend

| Location | Justification |
|---|---|
| `pfm/documents/infrastructure/storage.py`, class `S3ObjectStore` | The adapter needs a real S3-compatible server (MinIO in CI). Tests use `MemoryObjectStore`, and the contract is the same two methods (`put`, `get`). It is not exercised on a machine without MinIO. |
| `pfm/ledger/api/common.py`, the bare `raise` in the exception path | A problem response always raises first, so the re-raise is unreachable; it is kept so an unexpected error is never swallowed. |

## Not measured by the gates

- `frontend/tests/e2e/ledger.spec.ts` (Playwright) is excluded from unit coverage by design.
- Performance tests run with `-m performance` and are not part of the coverage run.
