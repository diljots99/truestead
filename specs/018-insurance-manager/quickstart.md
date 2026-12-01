# Quickstart: Insurance Manager (F16)

Runnable validation scenarios that prove F16 works end to end. Details are in
[contracts/openapi.yaml](contracts/openapi.yaml), [data-model.md](data-model.md) and
[research.md](research.md); nothing here duplicates them.

## Prerequisites

- F01 and F02 running locally (see their quickstarts), with the F01 stories for reclassification,
  documents and periods done.
- A household with four people: owner, spouse, child, parent; one registered vehicle (F15 stub or a free-text
  asset label until F15 exists).
- F10 obligations port backed by the stub adapter until F10 is built (plan.md Q1).
- Fixed test clock set to the dates shown below. Fixture data only from `tests/fixtures/anonymised/f16/`.

```powershell
docker compose up -d db redis
cd backend
uv run python manage.py migrate
uv run python manage.py seed_f16_fixture --tenant demo
uv run pytest tests/unit/insurance tests/property/insurance -q
uv run pytest tests/integration/insurance tests/isolation -q
uv run pytest tests/contract tests/acceptance/insurance -q
cd ../frontend
pnpm vitest run src/components/insurance
pnpm playwright test insurance
```

Set an explicit timeout on every command (constitution); a small run should finish in about 1 minute and
the full backend insurance suite in about 5 minutes. A run far over that is a defect to investigate.

## Scenario 1 — Record the five policies (US1, SC-003)

1. Create the ₹1 crore term plan, the ₹5 lakh family floater (owner, spouse, child), the ₹20 lakh super
   top-up with a ₹5 lakh deductible, the employer ₹3 lakh group health cover, and motor insurance.
2. Expect: the list totals cover by type; the floater shows each insured member, room-rent limit, co-pay,
   sub-limits and bonus; the super top-up shows "applies above ₹5,00,000.00"; the group cover is marked
   employer-provided with no premium and the employment condition; nominee shares sum to 100% or the save is
   refused.
3. Add waiting periods (30 days, 3 years, 2 years). Expect end dates computed from the policy start, or from
   the continuity date when one is set, and the running ones highlighted.
4. Expect policy numbers and nominee identifiers shown as the last 4 digits only; the reveal asks for
   re-authentication and writes an audit record.

## Scenario 2 — Premium matching and lapse alerts (US2, SC-001, SC-002)

1. Annual premium ₹18,500.00 due 15-Dec with 30-day grace. Post no payment; advance the clock to 15-Dec.
   Expect status "in grace period until 14-Jan" and one `premium_unmatched` alert through the F10 port.
2. Advance to 7 days before grace ends. Expect one `lapse_risk_urgent` alert. Re-run the daily job: no
   duplicates.
3. Advance past grace. Expect "may have lapsed — confirm with the insurer" and status not lapsed. Confirm the
   lapse (or attach an insurer notice): status becomes lapsed. Record a revival: status active.
4. Separate run: post a ₹18,500.00 payment to the insurer on 12-Dec. Expect it proposed with reasons,
   matched on confirmation, the due shown paid, pending alerts cancelled and no alert sent.
5. Attempt to create a payment with neither a ledger entry nor the declared flag: rejected by the database
   constraint (SC-002).
6. Renewal premium ₹21,200.00: the old and new amounts and the owner's reason are shown. Payment by the
   spouse's account records the spouse as payer and the due is still paid.

## Scenario 3 — Renewals and maturity (US3)

1. Motor policy ending 31-Dec: reminders at 01-Dec and 24-Dec. Record the renewal; the new term links to
   the old and carries insured persons, nominees, continuity and bonus.
2. Savings plan maturing with ₹5,40,000.00 credited: match the credit; the policy closes as matured, the
   proceeds post against the policy asset, and the difference from the last stated value and from cost is
   shown. Record a surrender with an amount received: surrender charge shown.

## Scenario 4 — Coverage view and targets (US4, SC-004)

1. With annual income ₹21,60,000.00 and a 10× life target: cover ₹1,00,00,000.00, target ₹2,16,00,000.00,
   difference ₹1,16,00,000.00, labelled "your target".
2. Adopt the rule of thumb "10× income plus outstanding loans" with loans ₹40,00,000.00: target
   ₹2,56,00,000.00 labelled "common rule of thumb, adopted by you", difference ₹1,56,00,000.00.
3. With no targets: only cover facts and the offer of rule-of-thumb starting points; no comparison.
4. A vehicle whose motor policy expired is listed "uninsured since {date}"; a member with no health policy
   is listed as having no recorded health cover; employer cover is marked employment-dependent.
5. Scan every response string: no product, insurer or amount to buy is ever suggested.

## Scenario 5 — Savings and unit-linked policies (US5, SC-005)

1. ULIP with ₹1,00,000.00 of matched premiums and a statement fund value of ₹1,12,400.00 on 31-Mar-2026:
   asset ₹1,12,400.00 (source, date), cost ₹1,00,000.00, difference ₹12,400.00. The premiums are transfers
   into the policy asset, not spending. A term premium remains spending.
2. No stated value: Unknown, listed in `policy_values`. A value older than 15 months: flagged stale with an
   alert.

## Scenario 6 — Claims (US6, SC-006)

1. Hospital expenses ₹62,000.00 posted; log a reimbursement claim: receivable ₹62,000.00, net spending
   reduced.
2. Match a ₹55,500.00 credit: the receivable clears to zero, ₹6,500.00 is out-of-pocket, remaining sum
   insured falls by ₹55,500.00.
3. A cashless claim: only the owner's own payment is in the ledger; the insurer-paid amount reduces
   remaining cover. After renewal the no-claim bonus change is shown.

## Scenario 7 — Tax feed (US7)

Request `GET /insurance/tax/premiums?financial_year=2026-27`. Expect the matched premiums, per person, with
policy type, insured persons, payer and hint; the total equals the matched payments for the year.

## Scenario 8 — Access and isolation (SC-007, SC-008)

1. As the spouse (insured on the floater, not proposer): sees the floater and their own claims; nominee area
   absent; the owner's term plan (spouse is not proposer, payer or insured) returns 404.
2. As a parent given a read-only grant on the health policy with areas details and premiums: nominees and
   claims absent; after revocation or expiry every call returns 404. A read-write grant's new entries show
   as Inferred.
3. As a user in another household: every endpoint refuses.
4. Hypothesis access properties and the isolation suite pass.

## Scenario 9 — Reading a document (FR-001a)

Add a synthetic policy schedule to the vault, request a suggestion, confirm with one edit. Expect nothing
saved before confirmation, a suggestion visible beside the form, and the same policy as manual entry.

## Expected outcomes and gates

- Every scenario passes; CI gates: 100% line and branch coverage on `pfm.insurance`, import-linter
  `insurance-isolation`, OpenAPI diff clean, schemathesis clean, no response schema exposes a full policy
  number or nominee identifier outside the reveal endpoints, Playwright axe zero violations in light and dark.
