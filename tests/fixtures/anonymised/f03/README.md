# F03 fixtures (anonymised, synthetic)

Nothing here is real: no real statements, account numbers, names or amounts (CLAUDE.md). No binary
files are committed. `generate.py` builds every statement and reader definition in memory from fixed
data, so two runs give identical bytes.

Each of the eight starting formats has an **invented layout** ("synthetic reference layout v1"). The
built-in readers shipped in `backend/pfm/ingestion/infrastructure/reference/readers/` are written for
these layouts. They must be replaced by readers built from the owner's own anonymised statements
before SC-001 is claimed (task T040, `docs/pending-work.md`).
