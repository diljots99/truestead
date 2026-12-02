# Pending work

Tasks deliberately deferred while building the essentials of each feature. They need tooling, a running
stack or people, not more code. Each row names the task in the feature's `tasks.md`.

## 003 Document vault (F09): 129 of 138 tasks done

| Task | What | Needs |
|---|---|---|
| T024 | OCR accuracy gate (`TextRecognizer` Tesseract adapter and benchmark, SC-004) | Tesseract installed |
| T078 | Playwright and axe tests for search, light and dark | Running stack |
| T079 | Re-run quickstart scenario 3 and the OCR benchmark; record figures in research R8 | Tesseract, running stack |
| T088 | Playwright and axe tests for the viewer, including phone viewport | Running stack |
| T120 | Playwright and axe tests for delete and restore | Running stack |
| T133 | SC-003 usability script and recorded checklist (5 participants, 1,000-document vault) | People |
| T134 | Mutation testing of the tokeniser and access rules with mutmut; record in research R20 | mutmut run |
| T137 | Full gate set in order, with estimated versus actual time | Running stack |
| T138 | Walk quickstart scenarios 1 to 9 on synthetic fixtures; confirm definition of done | Running stack |

## 004 Statement ingestion (F03): 61 of 69 tasks done

| Task | What | Needs |
|---|---|---|
| T040 | Replace the synthetic reference layouts of the eight built-in readers (HDFC Bank, SBI, ICICI Bank, IDFC FIRST Bank, Union Bank, slice, OneCard, SBI Card) with readers built from the owner's own anonymised statements, add real alert readers, and measure SC-001 | The owner's anonymised reference statements |
| T064 | Playwright and axe tests for the statements, review and settings screens in light and dark | Running stack |
| T065 | GreenMail IMAP integration test in CI and the fixture anonymisation CI step (`tests/fixtures/anonymised/check_no_real_data.py` exists and has a unit test) | GreenMail, CI |
| T066 | SC-002 and SC-009 timing runs (a representative month in under 5 minutes of owner time; 500 lines in under 1 minute), then decide whether the batched ledger path (R13) is needed | Running full stack |
| T067 | Connector authorisation spike: the OAuth 2.1 authorisation server with PKCE and dynamic client registration (`django-oauth-toolkit`), per-caller token passthrough in the MCP adapter, the Gmail and Microsoft consent redirects (`/mailboxes/oauth/callback`), and Gmail token lifetime for a personal project (R18). Built now: revocable bearer grants, scopes, redaction, audit, the MCP adapter and the app-password mailbox path | The owner's assistant and Google and Microsoft apps |
| T068 | Mutation testing of the gate, matching and trimming with mutmut; record in research R18 | Long mutmut run |
| T069 | Walk quickstart scenarios 1 to 12 on synthetic fixtures against the full stack and confirm the definition of done | Running full stack |
| T062 | Close the coverage gap: the F03 code is at 94% line and branch (124 tests) against the 100% gate. Open spots: engine edge branches (bracket and Cr/Dr amounts, odd date formats, flagged continuation rows), pipeline and posting error paths, reader fix paths for existing samples, assistant and mail adapter error branches, `tasks.collect_mail` with a connected mailbox, the document layout for xls and unreadable sheets. Then run the whole backend suite once with `--cov` | More tests, then a full run of about 20 minutes |
