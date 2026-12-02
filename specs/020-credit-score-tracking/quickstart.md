# Quickstart: validating Credit Score Tracking (F20)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F20 works end to end once it is implemented. It lists prerequisites, commands and
scenarios with expected results, and contains no implementation code. All reports, names, PANs and
amounts are **synthetic**, generated from templates (CLAUDE.md, "No real financial data"). No real bureau
report is ever used or committed.

## Prerequisites

- The F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)), F02 and F09
  implemented and passing (accounts, institutions, people; vault with password-protected PDFs).
- F03's reader runtime available for the report document kind (plan.md, assumption A2), or the fallback
  layout engine in `credit.domain.layouts`.
- F19, F05 and F10 registered **or** their fakes enabled (`CREDIT_USE_FAKE_PROVIDERS=1` in the test
  environment; the dev seed registers fake card, loan and reminder providers so every scenario runs
  before those features exist). When a real provider is missing, the report screen says so (see scenario 4).
- One anonymised real-layout report per bureau from the owner is in `tests/fixtures/anonymised/f20/real-layout/` (task T110); without it, scenario 1 passes on synthetic reports only and the bureau is marked "synthetic only".
- `.env` has the F20 variable names (names only in `.env.example`): the per-tenant blind-index key
  (shared with F02) and, optionally, `CREDIT_AI_READING_ENABLED` (off by default).

## Setup

```powershell
docker compose up -d postgres redis minio clamav
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_f20_fixtures
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_f20_fixtures` generates the synthetic reports under `tests/fixtures/anonymised/f20/` (four bureaus,
one password-protected, one with no score, one with a changed layout, one with a planted count mismatch)
and seeds a household whose platform records match them except for the planted differences below.
`seed_dev_household` (extended for F20) adds members "Self" and "Spouse" (with logins) and "Mother"
(without a login).

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/credit
```

```powershell
cd backend; uv run pytest tests/acceptance/credit tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test credit
```

Expected: every command exits 0; coverage is 100% line and branch; import-linter reports `credit`
imports only `common`, `audit.application`, `identity.application` and `documents.application`, and that
no module imports `credit` internals; the contract tests show the implementation matches the OpenAPI file.
Record the estimated and actual run time of each command (Constitution, bounded run time).

## Validation scenarios

Each names the spec acceptance scenarios it proves. Run through the UI, or through the API with the
generated client.

1. **Upload and read (US1, SC-001).** Upload the synthetic password-protected CIBIL report through the
   vault, entering the password. *Expect:* the original is stored unaltered (byte-identical download after
   re-authentication); the report shows bureau, date, member and score; accounts and enquiries counts equal
   the report's summary; personal details show masked. Repeat for Experian, Equifax and CRIF High Mark:
   100% of scores, accounts and enquiries read exactly.
2. **Reading check blocks bad reports (US1 #3).** Upload the report with a planted count mismatch.
   *Expect:* state "needs review", each failed comparison shown (expected, found, where), and **no**
   accounts, enquiries, personal details or flags recorded (verify with a database count).
3. **Duplicates (US1 #5).** Upload the same report again, then a re-saved copy with different bytes but
   the same report number. *Expect:* the first is a vault duplicate; the second is recorded as `duplicate`
   pointing at the first; neither adds accounts.
4. **Unknown accounts (US2, SC-002, SC-004).** Open the CIBIL report seeded with 9 accounts, 7 present in
   the platform. *Expect:* within 15 seconds of opening, the top shows "2 accounts not in the platform";
   7 matched, 2 flagged unknown with lender, type, open date, ownership, sanctioned amount, balance and
   status; platform loans or cards not on the report are listed, with private loans marked expected
   absent. Disable the card provider and reopen: *Expect:* a visible notice that cards were not checked,
   and no card account is shown as unknown on that basis.
5. **No wrong silent match (SC-002).** Open the report whose two lenders have similar names and one
   fully masked number. *Expect:* ambiguous accounts are `possible match` with candidates listed, never
   `matched`; confirming one carries to the next report without asking again; changing a printed field
   asks again.
6. **Act on an unknown account (US2 #3).** Use "Add as record": *Expect:* the owning feature's create form
   opens pre-filled with the outstanding marked Derived and the report as source; on save the account
   shows linked and the flag clears. Use "Link to existing" and "Not mine — dispute" on the other
   account: a dispute is created in the same step, the flag shows disputed.
7. **Problems (US3, SC-003).** Open the report with a 30-days-late month, a settled account, a balance ₹12,000
   above the platform's, an overdue amount, and a closed loan reported open. *Expect:* five flags with the
   month and days past due, the platform's agreement or "platform unknown", the adverse status, the
   ₹12,000.00 difference with the reporting-delay note, and the possible reporting error. Unknown platform
   balance shows "platform balance unknown", not zero. 100% of planted problems are flagged.
8. **Suggestions (US3 #6, SC-008).** With a card limit ₹2,00,000.00, report balance ₹1,24,000.00 and the
   threshold at 30%. *Expect:* "Card utilisation is 62% (₹1,24,000 of ₹2,00,000); paying ₹64,000 before the
   statement date (…) brings it to 30%", with the facts, the rule and its version shown; no score change
   predicted; no payment button. Change the threshold in settings: the amount recomputes. Dismiss it, run
   a recheck: it stays dismissed; change the card balance and it returns. The banned-content test passes
   over every template.
9. **Enquiries (US4).** Mark 3 of 4 enquiries recognised and 1 not. *Expect:* the unrecognised one is
   flagged and offered for dispute; upload a newer report that repeats them: markings carry over.
10. **History and differences (US5).** With three CIBIL reports and one Experian report, open history.
    *Expect:* two separate lines, each on its own scale, no combined line; a "no score" report shows as
    "no score — insufficient history", not zero; the latest report's age is noted when older than the
    refresh interval. Open differences between the second and third CIBIL reports: *Expect:* exactly the
    planted changes, with no statement of which change moved the score.
11. **Disputes and reminders (US6).** Record a dispute linked to a flag with a correspondence document;
    upload a later report where the item is corrected. *Expect:* the dispute shows "resolution suggested";
    it resolves only after confirmation. *Expect:* a refresh reminder 3 months after the last report (shown
    on the overview even with the null reminder provider), rescheduled when a new report is recorded; the
    reminder text carries no score or account detail.
12. **Layout change and reader fix (FR-002a).** Upload the changed-layout report. *Expect:* it goes to
    review and records nothing. Submit a fixed reader through the assistant connector (test double); it is
    saved only when all attached sample reports pass the check; re-run reading: the report records. The
    audit shows the masked sample submission with its hash and no identifier.
13. **Privacy and access (FR-014, FR-016, SC-006, SC-007).** As the member "Spouse": see only their own
    reports; as "Self" (owner): see everyone's; as a household member with a shared account but no
    credit access: 404 for every endpoint, no mention in any summary, coverage or reminder. Mother (no
    login): owner only. No grant endpoint exists. Personal details are masked in every view, export, log
    and audit record; reveal needs re-authentication and is audited without values. A second household's
    user gets 404 everywhere (isolation suite).
14. **No bureau access (FR-004, SC-005).** Run scenarios 1–12 with network egress blocked except the test
    storage. *Expect:* all pass; the static check finds no HTTP client in `credit` outside the two
    owner-enabled adapters; no schema field carries a bureau credential; `integration_enabled` cannot be
    set to true.
14a. **Same account, two bureaus.** Link a loan that appears on both a CIBIL and an Experian report to one platform record. *Expect:* the comparison lists both bureaus' balances and statuses with the differing fields named, and no combined score.
15. **Deleting a report.** Delete the report's vault document (re-authentication, impact preview).
    *Expect:* the preview lists the dependent credit rows; the report becomes superseded; the score point
    remains unless the owner picks "delete all data from this report"; disputes and their documents remain.

## Pre-ship UI checklist

Run the checklist in [../../DESIGN_RULES.md](../../DESIGN_RULES.md) and `design-system/accessibility.md`
for each route (`/credit`, `/credit/reports`, `/credit/reports/[id]`, `/credit/history`,
`/credit/enquiries`, `/credit/disputes`, `/credit/suggestions`, `/settings/credit`) in light and dark mode,
with the automated axe scan at zero violations and the raw-value lint clean.
