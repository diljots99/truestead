# Bill fixtures (F08)

This folder is for **anonymised** bills only: the owner's own electricity and broadband bills with
the name, address, consumer number and account numbers replaced, kept as email text and PDF.

The files here are **synthetic** stand-ins (made-up billers and numbers), as the typed reading a bill
reader would hand over. `backend/tests/integration/obligations/test_reference_bills.py` runs them (T153).
The owner's real anonymised bills are still to come.

Nothing real is committed yet. The F08 tests build `BillRead` values in code from synthetic figures
(`backend/tests/integration/obligations/test_ports_and_jobs.py`) because the bill readers belong to
the ingestion work (F03/004) and were not built when F08 was implemented. See "008 Bills and
obligations" in `docs/pending-work.md` for the reference-bill exactness test (T153) that needs them.

Rules: no real consumer numbers, names, addresses or PANs. `check_no_real_data.py` one folder up
scans this tree.
