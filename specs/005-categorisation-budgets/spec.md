# Feature Specification: Categorisation & Budgets

**Feature Branch**: `005-categorisation-budgets` (spec directory; no git branch created)

**Created**: 2026-11-28 (numbered F04 in the feature catalogue; the spec directory and plan use 005)

**Status**: Draft

**Input**: User description: "Specify F04", drawn from `docs/requirements/feature-catalogue.md` (F04
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-004 ("help plan for budget categorise"), R-010 (budget part), R-024 (automatically
categorise transactions), R-026 (identify recurring payments), R-027 (detect unusual spending),
R-037 (UPI tracking), R-064 (under 3 seconds per categorisation decision). Constitution Principles
IV and V (primary), I, II, VI, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: monthly and annual budgets; category-wise
limits; help categorise.

**Depends on**: F01 Ledger core (`specs/001-ledger-core`) for categories, category tags and
recurring items; F02 Accounts (`specs/002-account-management`) for transfers; F03 Ingestion
(`specs/004-statement-ingestion`) for imported lines and parsed UPI details.

## Overview

Every rupee of income and spending must end up in a category, quickly. This feature categorises
imported and entered transactions automatically using rules — the owner's own and a shared starter
set of common Indian merchants — and learns new rules from the owner's corrections. Whatever it
cannot categorise confidently goes to a fast triage queue designed for decisions in under 3 seconds
each, with bulk actions. On top of the categorised ledger, the owner sets monthly and annual budgets
per category and sees budget against actual. The feature also spots recurring payments, flags unusual
spending with a plain explanation, and gives UPI spend views.

## Clarifications

### Session 2026-11-28

- Q: Who should budgets belong to, now that household members only see their own accounts? → A:
  Both household and personal budgets: the owner sets household budgets over everyone's spending;
  each member may set personal budgets over the accounts they can see; members see household budget
  totals only when the owner shares them.
- Q: When no rule can categorise a transaction, may AI suggest a category? → A: Routine
  categorisation stays rule-based. AI can help in two opt-in ways: in-platform suggestions only when the
  owner supplies their own AI key (low confidence, never auto-applied), and the owner's assistant
  through the connector reviewing the triage queue and proposing rules for the owner to accept.
- Q: What should happen to unspent budget at the end of a month? → A: A user setting, changeable
  any time: roll over or never roll over (default plus per-category). At period end the system shows
  unspent amounts and suggests putting them towards goals or investing; the owner decides.

### Session 2026-12-02

- Q: Which defaults does the owner accept for the plan's open questions? → A: Accept the plan default for
  each, which amends this spec as follows: a rule's split result is a suggestion the owner confirms and is
  never applied automatically (FR-002); a rule the owner pins in an order beats specificity, and unpinned
  rules follow specificity (FR-016); "expected" suppresses by type: new payee by payee, duplicate by payee
  and amount within 5%, higher than usual by category and month, fee spike by fee kind (FR-032); a recurring
  proposal that was dismissed returns only when the frequency differs or the typical amount is more than 25%
  from the dismissed one (FR-029); the first AI provider is Anthropic; a refund is suggested the category of
  an earlier purchase from the same payee (within 90 days, at least that amount) at medium confidence and
  never applied automatically; members categorise one line at a time on their own accounts.

## Scope boundaries

- **In scope**: automatic categorisation, rule learning, the triage queue, bulk categorisation,
  recurring-payment detection (proposals), unusual-spending detection, UPI spend views, monthly and
  annual budgets with category limits, budget-versus-actual, budget alerts in the app.
- **Out of scope (other features)**: reminders and subscriptions management (F10, which uses the
  recurring payments found here); alerts over email, push, Telegram, WhatsApp or SMS (F10 channels);
  goals (F08); forecasts (F11); dashboard tiles (F07).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - New transactions are categorised automatically (Priority: P1)

After a statement is posted, most of its lines are already categorised: "SWIGGY" as Food delivery,
"BESCOM" as Electricity, the salary credit as Salary. Each automatic choice shows which rule made it
and how confident it is. Lines the system is not confident about stay for the owner to decide.

**Why this priority**: Automatic categorisation (R-024) is what makes the 30-minute monthly close
possible; without it the owner categorises ~300 lines by hand.

**Independent Test**: Post a representative month of statements with an owner rule set and the
shared starter rules, and confirm the share of lines categorised automatically, that each shows its
rule and confidence, and that low-confidence lines are left in the triage queue.

**Acceptance Scenarios**:

1. **Given** an owner rule "payee SWIGGY → Food delivery", **When** a SWIGGY UPI line is posted,
   **Then** it is categorised as Food delivery, marked automatic, showing the rule and high
   confidence.
2. **Given** no owner rule for "ZEPTO" but a shared starter rule "ZEPTO → Groceries", **When** a
   ZEPTO line is posted, **Then** it is categorised as Groceries with the starter rule shown, unless
   the owner has turned starter rules off.
3. **Given** a line matched by two rules pointing to different categories, **When** categorised,
   **Then** the owner's rule wins over a starter rule; between two owner rules, the more specific
   rule wins; if still tied, the line goes to triage with both suggestions.
4. **Given** a line no rule matches confidently, **When** posted, **Then** it stays Uncategorised
   and appears in the triage queue with the best suggestions, if any.
5. **Given** a line marked as an own-account transfer (F02), **When** categorisation runs, **Then**
   it is not given an income or expense category.
6. **Given** any automatic categorisation, **When** the owner views the entry, **Then** it is clearly
   distinguishable from a category the owner chose.

---

### User Story 2 - Triage what is left, fast (Priority: P1)

The owner opens the triage queue and works through uncategorised and low-confidence lines one after
another, from keyboard or touch: accept the suggestion, pick another category, split, or mark as a
transfer. Similar lines (same payee) can be categorised together in one action.

**Why this priority**: Binding target of under 3 seconds per categorisation decision with bulk
actions (Principle V, R-064). Uncategorised items must be visible, never hidden (Principle IV).

**Independent Test**: With 100 lines in the queue, time an owner accepting or choosing categories and
confirm the median decision under 3 seconds; categorise 20 lines of one payee with a single action.

**Acceptance Scenarios**:

1. **Given** a queue item with a suggestion, **When** the owner accepts it with one key or tap,
   **Then** the category is applied and the next item appears immediately.
2. **Given** a queue item, **When** the owner types the first letters of a category, **Then**
   matching categories (including parent paths such as "Home › Electricity") are offered and one
   key applies the choice.
3. **Given** 20 uncategorised lines from the same payee, **When** the owner selects "apply to all
   from this payee", **Then** all 20 are categorised in one action and the owner is offered to save
   it as a rule.
4. **Given** a queue item that is really a split purchase, **When** the owner chooses split, **Then**
   the F01 split form opens pre-filled with the amount.
5. **Given** a queue item that is a payment to the owner's own account, **When** the owner marks it
   as a transfer, **Then** it is handed to F02 transfer matching and leaves the queue.
6. **Given** the queue, **When** viewed, **Then** it shows the count and total amount still
   uncategorised for the month, and the uncategorised total is included in the month's spending
   totals, labelled.

---

### User Story 3 - The system learns from corrections (Priority: P1)

When the owner changes a category — for example from "Shopping" to "Medical" for payee "APOLLO
PHARMACY" — the system offers to remember it as a rule for that payee, and on the owner's choice also
recategorises earlier lines from that payee. Rules can be viewed, edited, ordered and turned off.

**Why this priority**: Principle IV requires learning from corrections; without it the triage queue
never shrinks.

**Independent Test**: Correct one line's category, accept "always use this for this payee", confirm a
rule exists, that the next import of that payee is categorised by it, and that optionally applying it
to past lines recategorises them by new category-tag versions (F01), with no posted entry changed.

**Acceptance Scenarios**:

1. **Given** the owner corrects a line from Shopping to Medical, **When** they choose "always for
   APOLLO PHARMACY", **Then** a rule is created recording that it came from this correction.
2. **Given** the new rule, **When** the owner chooses to apply it to past lines, **Then** they see
   how many lines and which periods would change, and on confirmation each change is recorded as a
   new version of the line's F01 category tag with an audit record (no posted entry is changed and no
   ledger entry is posted); lines in locked periods (when locking is on) are listed and left unchanged
   unless the owner unlocks.
3. **Given** the owner corrects the same payee to different categories on different occasions,
   **When** the system considers learning, **Then** it does not create a rule silently; it proposes a
   rule with lower confidence or a rule conditioned on amount, for the owner to accept.
4. **Given** the rules list, **When** the owner edits, reorders or disables a rule, **Then** future
   categorisation follows the change, past categorisations are unchanged unless re-applied, and the
   change is audited.
5. **Given** a rule, **When** viewed, **Then** it shows its conditions (payee, UPI ID, narration
   text, account, amount range, direction), its category, its origin (owner-made, learned from a
   correction, starter) and how many lines it has categorised.

---

### User Story 4 - Set budgets and see budget versus actual (Priority: P1)

The owner sets a monthly budget per category (Groceries ₹12,000, Food delivery ₹4,000, Fuel ₹5,000)
and annual budgets for lumpy categories (Insurance premiums ₹60,000 per financial year). They see,
for the month and year to date, how much is spent against each budget, what remains, and which
categories are over.

**Why this priority**: Budgets are an explicit owner requirement (R-004, R-010) and, with
categorisation, the main reason the owner records spending at all.

**Independent Test**: Set three monthly and one annual budget, post a month of categorised
transactions, and confirm each budget-versus-actual figure is computed from the categorised ledger,
including parent-category roll-ups and the uncategorised amount shown separately.

**Acceptance Scenarios**:

1. **Given** a Groceries budget of ₹12,000.00 for November and ₹9,450.00 spent, **When** the owner
   views budgets, **Then** Groceries shows ₹9,450.00 actual, ₹2,550.00 remaining and 79% used.
2. **Given** a parent category "Food" with budgets on its children and none on itself, **When**
   viewed, **Then** Food shows the sum of its children's budgets and actuals.
3. **Given** a budget on parent "Food" of ₹20,000.00 and children budgets summing to ₹18,000.00,
   **When** viewed, **Then** the parent budget governs the parent total and the unallocated
   ₹2,000.00 is shown.
4. **Given** spending in categories with no budget, **When** viewed, **Then** it is shown as
   "unbudgeted spending" with its total, never left out.
5. **Given** an annual Insurance premiums budget of ₹60,000.00 for FY 2026-27, **When** viewed in
   November, **Then** the year-to-date actual from April is shown against it.
6. **Given** budget figures, **When** displayed, **Then** budgets (plans) are visually distinct from
   actuals (facts), and every actual opens the list of transactions behind it.
7. **Given** a December with no budgets yet, **When** the owner chooses "copy from November" or "use
   my 3-month average", **Then** budgets are proposed for review; averages are labelled as
   suggestions and nothing is saved until the owner confirms.

---

### User Story 5 - Be warned when spending runs ahead of budget (Priority: P2)

When a category reaches 80% of its budget, and again when it passes 100%, the owner sees an in-app
alert stating the category, the amount spent, the budget and the days left in the period.

**Why this priority**: Turns budgets from a report into a control, but budgets are useful without
alerts.

**Independent Test**: With a ₹4,000 Food delivery budget, post spending to ₹3,250 and then ₹4,100, and
confirm one 80% alert and one over-budget alert appear in the app with the right figures, once each.

**Acceptance Scenarios**:

1. **Given** a ₹4,000.00 budget, **When** posted spending reaches ₹3,250.00, **Then** an in-app alert
   "Food delivery: ₹3,250.00 of ₹4,000.00 (81%), 12 days left" appears once.
2. **Given** spending passes ₹4,000.00, **When** the next posting lands, **Then** an over-budget
   alert appears once.
3. **Given** a reversal brings spending back under a threshold, **When** it crosses the threshold
   again, **Then** the alert appears again.
4. **Given** the owner turns off alerts for a category, **When** thresholds are crossed, **Then** no
   alert appears for it.

---

### User Story 6 - Spot recurring payments (Priority: P2)

The system notices payments that repeat — Netflix every month for ₹649, a SIP on the 5th, rent to the
same UPI ID — and proposes each as a recurring item, so it can be tracked as an expectation (F01)
and later as a subscription or bill (F10).

**Why this priority**: Feeds subscriptions, reminders and forecasts (R-026), but is not needed for
categorising or budgeting.

**Independent Test**: With six months of history containing four true recurring payments and some
one-off payments to the same payees, confirm the four are proposed with frequency, typical amount and
next expected date, and no one-offs are proposed.

**Acceptance Scenarios**:

1. **Given** six monthly debits of ₹649.00 to "NETFLIX" around the 14th, **When** detection runs,
   **Then** a recurring payment is proposed: payee Netflix, monthly, ₹649.00, next expected around
   the 14th, with the six past payments listed as evidence.
2. **Given** a monthly payment whose amount varies (an electricity bill), **When** detected, **Then**
   it is proposed with "amount varies" and the observed range.
3. **Given** a proposal, **When** the owner accepts it, **Then** an F01 recurring item is created
   with the past payments linked as fulfilled occurrences; dismissing it stops it being proposed
   again for that payee unless the pattern changes.
4. **Given** fewer than three occurrences, **When** detection runs, **Then** no proposal is made.

---

### User Story 7 - Flag unusual spending (Priority: P2)

The owner is alerted in the app to spending that looks out of the ordinary: a large payment to a new
payee, a category well above its usual level, the same charge twice, or a jump in bank or card fees.
Each alert explains why it was raised and can be dismissed or marked "expected".

**Why this priority**: Catches mistakes, fraud and fee leakage (R-027; Phase A found ₹1.04L of card
charges in a year), but is a layer on top of categorised data.

**Independent Test**: Seed history, then post a ₹15,000 payment to a new payee, a duplicate ₹2,999
charge within a day, a Food delivery month at double its average, and a new late-payment fee, and
confirm one explained alert for each and none for normal transactions.

**Acceptance Scenarios**:

1. **Given** a payment of ₹15,000.00 to a payee never paid before, **When** posted, **Then** an alert
   "New payee, large amount" is raised showing the amount and the threshold used.
2. **Given** two charges of ₹2,999.00 from the same merchant on the same card within 24 hours,
   **When** posted, **Then** a "Possible duplicate charge" alert lists both.
3. **Given** a category whose month-to-date spending is more than 50% and at least ₹1,000.00 above
   its average for the previous six months, **When** that is reached, **Then** a "Higher than usual"
   alert shows the current figure and the six-month average.
4. **Given** a fee, interest or penalty charge of a kind not seen in the last 12 months, or fees in a
   month exceeding their 12-month monthly average by 50%, **When** posted, **Then** a "Fee spike"
   alert is raised.
5. **Given** an alert, **When** the owner marks it "expected", **Then** it is closed, and the same
   payee and amount pattern does not raise that alert type again.
6. **Given** insufficient history (less than three months for a category), **When** checks run,
   **Then** "Higher than usual" is not raised for that category, rather than guessing a baseline.

---

### User Story 8 - See where UPI money goes (Priority: P3)

The owner views UPI spending for any period by payee, by UPI ID, by category and by account, with
the top payees, the number of payments, and payments to people separated from payments to
merchants.

**Why this priority**: UPI is the bulk of the owner's payment volume (R-037), but the same data is
already visible through categories.

**Independent Test**: For a month of imported UPI lines, confirm the UPI total equals the sum of all
UPI-marked lines, top payees are correct, and person-to-person payments are separated.

**Acceptance Scenarios**:

1. **Given** a month of UPI lines, **When** the owner opens UPI spending, **Then** they see total UPI
   outflow and inflow, count of payments, and top 10 payees by amount, each opening its transactions.
2. **Given** a UPI payee that is a registered Person (F01/F02) or that the owner marks as a person,
   **When** shown, **Then** it appears under payments to people, separately from merchants.
3. **Given** own-account transfers made by UPI, **When** shown, **Then** they are excluded from UPI
   spending and listed separately as transfers.

---

### Edge Cases

- **Refunds**: a refund from a merchant is categorised to the same category as the purchase and
  reduces that category's actual; it does not count as income.
- **Partly business, partly personal spending**: split per F01; expenses claimed back from the
  company are categorised as a receivable from the company, not as spending (constitution: personal
  versus company finance).
- **Loan EMIs**: only the interest part is an expense; the principal part is a transfer to the loan
  and is not budgeted as spending (B-002).
- **Card purchases**: categorised once, at purchase; the later card bill payment is a transfer and
  never categorised as spending.
- **Category deactivated** while it has a budget or rules: the owner is asked to move the budget and
  rules to another category first.
- **Rule that would categorise into a deactivated category**: not applied; the line goes to triage.
- **Budget period edits**: changing a past month's budget is allowed and audited; actuals never
  change because of a budget change.
- **Mid-month budget creation**: the full month's actuals count against it.
- **Annual budget period**: Indian financial year (April–March) by default; calendar year if the
  owner chooses for that budget.
- **Recategorising in a locked period**: not allowed without unlocking (F01 rule); the triage queue
  shows such items as locked.
- **Very small amounts** (₹1 verification debits): categorised like any other; not excluded.
- **Payee name variants** ("SWIGGY", "Swiggy Ltd", "swiggy@ybl"): rules may match on UPI ID as well
  as name; variants the owner links are treated as one payee for rules and views.

## Requirements *(mandatory)*

### Functional Requirements

**Automatic categorisation**

- **FR-001**: System MUST attempt to categorise every newly posted income or expense line
  (imported or entered) using rules, and MUST NOT categorise own-account transfers as income or
  expense.
- **FR-002**: Rules MUST be able to match on payee name (exact or contains), UPI ID, narration text,
  account, direction and amount range, and MUST assign one category or a split by fixed amounts or
  percentages.
- **FR-003**: System MUST provide a shared, read-only starter rule set for common Indian merchants
  and billers, which the owner can turn off as a whole or per rule; owner rules MUST take precedence
  over starter rules, and more specific owner rules over less specific ones.
- **FR-004**: Every automatic categorisation MUST record the rule that produced it and a confidence
  level (high, medium, low), both visible on the entry, and MUST be visibly distinct from an
  owner-chosen category.
- **FR-005**: Only high-confidence results MUST be applied automatically; medium and low results MUST
  be offered as suggestions in the triage queue, leaving the line Uncategorised until decided.
- **FR-006**: Every category assignment or change on a posted line MUST be recorded as a new version
  of its F01 category tag with an audit record (who or which rule, when, old and new category); the
  posted entry MUST NOT change and no ledger entry is posted for a category change.
- **FR-007**: Categorisation MUST run without sending transaction data to external services unless
  the owner explicitly authorises a specific integration.
- **FR-007a**: Routine categorisation MUST be rule-based and deterministic. If the owner supplies their
  own AI provider key (off by default; stored encrypted, never displayed, revocable), lines no rule
  matches MAY receive an AI-suggested category, shown as a low-confidence suggestion in the triage queue
  and never applied automatically; each use MUST be audited and identifiers redacted where possible.
- **FR-007b**: Through the assistant connector (the same owner-authorised connector as F03 FR-009c),
  the owner's own AI assistant MAY read the triage queue within the granted scope and propose rules or
  categories; proposals MUST be accepted by the owner before they take effect, and every connector
  action MUST be audited.

**Triage queue**

- **FR-008**: System MUST keep a triage queue of every Uncategorised line and every line with a
  pending suggestion, showing the month's uncategorised count and amount.
- **FR-009**: Uncategorised amounts MUST be included and labelled in every spending total; they are
  never hidden.
- **FR-010**: From the queue the owner MUST be able, with one key or tap per action, to accept a
  suggestion, choose a category by typing, split the line, mark it as a transfer, or skip it.
- **FR-011**: System MUST support bulk categorisation: selecting many lines (including "all lines
  from this payee" and "all lines matching this search") and applying one category in one action.
- **FR-012**: The queue MUST present the next item immediately after a decision, so a decision takes
  under 3 seconds.

**Learning**

- **FR-013**: When the owner changes a category, System MUST offer to save a rule for that payee (or
  UPI ID), recording that it was learned from that correction.
- **FR-014**: System MUST offer to apply a new or changed rule to past lines, showing the lines and
  periods affected before applying, and MUST skip lines in locked periods, listing them.
- **FR-015**: When the owner's corrections for a payee conflict, System MUST NOT create a rule
  automatically; it MAY propose an amount-conditioned rule or a lower-confidence rule for the owner
  to accept.
- **FR-016**: The owner MUST be able to view, edit, reorder, disable and delete rules; each rule MUST
  show its conditions, category, origin and the number of lines it has categorised. Changes are
  audited and do not change past categorisations unless re-applied.
- **FR-017**: The owner MUST be able to link payee name variants and UPI IDs as one payee for rules
  and views.

**Budgets**

- **FR-018**: System MUST let the owner set budgets per expense category (and optionally income
  targets per income category) for monthly periods and for annual periods (Indian financial year by
  default, or calendar year).
- **FR-018a**: Budgets MUST have a scope: household (set by the owner; actuals from all household
  spending) or personal (set by any member, including the owner; actuals only from accounts that member
  holds or is responsible for, counted at their responsibility share). Members MUST see household
  budget totals only when the owner shares that budget with them.
- **FR-019**: Budget actuals MUST be computed only from posted, categorised ledger entries for the
  period; refunds reduce actuals; transfers, card bill payments, loan principal and asset purchases
  are excluded.
- **FR-020**: System MUST show for each budget: budget, actual, remaining, percentage used and, for
  the current period, days left; and for annual budgets, the year-to-date actual.
- **FR-021**: Parent categories MUST roll up their children's budgets and actuals; a parent with its
  own budget MUST show any amount not allocated to children.
- **FR-022**: Spending in categories without a budget MUST be shown as unbudgeted spending with its
  total.
- **FR-023**: Budgets MUST be presented as plans, visually distinct from actual facts; every actual
  MUST open the transactions behind it.
- **FR-024**: System MUST let the owner create a period's budgets by copying another period or from
  the average of the last 3 or 6 months, presented as suggestions for review before saving.
- **FR-025**: Budget changes MUST be audited, and MUST never change actuals.
- **FR-025a**: Rollover MUST be a budget owner's setting, changeable at any time: "roll over" (unspent or
  overspent amounts carry into the next period's remaining) or "never roll over" (the initial setting), as a default for all
  their budgets with per-category overrides. A change applies from the next period; past periods keep
  the setting that was in force.
- **FR-025b**: At each period end, for budgets with unspent amounts that are not rolled over, System
  MUST show the unspent total and suggest putting it towards a goal (F08, for example by increasing an
  earmark) or investing it; suggestions MUST name no product, MUST move no money, and act only when the
  owner chooses (an earmark change through F08, or a reminder for the owner to invest).

**Budget alerts**

- **FR-026**: System MUST raise an in-app alert once when a budget reaches 80% and once when it
  exceeds 100%, stating category, actual, budget and days left; an alert re-arms if spending falls
  back below the threshold and crosses it again.
- **FR-027**: The owner MUST be able to change the thresholds and turn alerts off per category.

**Recurring payments**

- **FR-028**: System MUST detect payments to the same payee (or UPI ID) recurring at a regular
  interval (weekly, monthly, quarterly, yearly) with a stable or bounded amount, after at least three
  occurrences, and propose each as a recurring item with frequency, typical amount or range, next
  expected date and evidence.
- **FR-029**: Accepting a proposal MUST create an F01 recurring item with past occurrences linked as
  fulfilled; dismissing MUST stop re-proposal for that payee unless the pattern changes materially.

**Unusual spending**

- **FR-030**: System MUST raise explained in-app alerts for: (a) a payment to a payee never paid
  before above ₹5,000.00; (b) two or more charges of the same amount from the same payee on the same
  account within 24 hours; (c) a category's month-to-date spending more than 50% and at least
  ₹1,000.00 above its previous six-month monthly average; (d) a fee, interest or penalty charge of a
  kind not seen in the previous 12 months, or monthly fees more than 50% above their 12-month monthly
  average.
- **FR-031**: Each unusual-spending alert MUST state the rule that triggered it and the figures
  compared, and MUST NOT be raised for a category with less than three months of history (check c).
- **FR-032**: The owner MUST be able to dismiss an alert or mark it "expected"; "expected" MUST
  suppress the same alert type for the same payee and amount pattern. Thresholds MUST be adjustable
  by the owner.

**UPI views**

- **FR-033**: System MUST show UPI outflow and inflow for any period by payee, UPI ID, category and
  account, with payment counts and top payees, each opening its transactions.
- **FR-034**: UPI views MUST separate payments to people from payments to merchants, and MUST exclude
  own-account transfers from UPI spending.

**Access**

- **FR-035**: Rules, budgets, alerts and views MUST be visible only to the owning household and
  isolated from every other household; rules and budgets are stored per household. Within the
  household, members other than the owner MUST see lines, budget actuals, alerts and UPI views only
  for accounts they hold or are responsible for (F01 FR-040a); only the owner MAY change household
  rules and household budgets; each member MAY create and change their own personal budgets.

### Key Entities *(include if feature involves data)*

- **Categorisation rule**: conditions (payee, UPI ID, narration text, account, direction, amount
  range), result (category or split), priority, origin (owner-made, learned from a correction,
  starter), enabled flag, usage count.
- **Starter rule set**: shared, read-only, versioned rules for common Indian merchants and billers.
- **Categorisation record**: on a line — the category applied, by whom or which rule, the
  confidence, and the F01 category-tag version that holds it.
- **Suggestion**: a pending proposed category for a line, with confidence and the rule behind it.
- **Payee**: a normalised payee with its name variants and UPI IDs, optionally marked as a person.
- **Budget**: a planned amount for a category and period (month, financial year or calendar year),
  with a scope (household, or personal to one member), sharing setting and alert thresholds.
- **Budget alert**: a threshold crossing for a budget, with figures and state.
- **Recurring payment proposal**: detected payee, frequency, amount or range, next expected date,
  evidence lines, state (proposed, accepted, dismissed).
- **Unusual-spending alert**: type, triggering figures and rule, related lines, state (open,
  dismissed, expected).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After the owner has used the system for three months, at least 85% of a representative
  month's income and expense lines (about 300) are categorised automatically at high confidence.
- **SC-002**: At least 98% of high-confidence automatic categorisations are left unchanged by the
  owner (measured as the share not corrected within the month).
- **SC-003**: The median categorisation decision in the triage queue takes under 3 seconds, and
  categorising 20 lines from one payee takes a single action.
- **SC-004**: Categorising a representative month that starts with 300 lines takes the owner under
  10 minutes in total, within the binding 30-minute monthly close.
- **SC-005**: Budget-versus-actual figures match hand-computed values from the categorised ledger to
  the paisa in 100% of test cases, including roll-ups, refunds and exclusions.
- **SC-006**: In seeded test history, at least 90% of true recurring payments are proposed and no
  more than 1 in 10 proposals is a false positive.
- **SC-007**: In seeded test data, 100% of planted unusual-spending cases of each type raise an alert,
  and fewer than 3 alerts per month are raised on normal history.
- **SC-008**: 100% of automatic categorisations show their rule and confidence; 100% of category
  changes on posted lines exist as category-tag versions with audit records, and 0 change a posted
  entry.
- **SC-009**: The uncategorised amount is shown in 100% of spending totals where it is non-zero.
- **SC-010**: Cross-household access attempts to rules, budgets and alerts are refused in 100% of
  automated isolation tests.

## Assumptions

- **Rules first, AI low (clarified 2026-11-28)**: categorisation is driven by explicit rules (owner,
  learned and starter). AI helps only by suggesting (with the owner's own key) or by the owner's
  assistant proposing rules through the connector; AI suggestions are low confidence and never
  auto-applied.
- **Confidence**: high = an enabled owner rule or an exact starter-rule match with no conflict;
  medium = a starter rule on a partial match or a learned rule with some conflicting history; low =
  anything else.
- **Budget scopes (clarified 2026-11-28)**: household budgets cover the household's full categorised
  spending; personal budgets cover one member's accounts at their responsibility share.
- **Thresholds**: ₹5,000 new-payee amount, 50% / ₹1,000 category band, 24-hour duplicate window, 80%
  and 100% budget alerts are starting defaults, adjustable by the owner.
- **Alert delivery**: alerts appear in the app in this feature; delivery over other channels comes
  with F10.
- **Rollover is a setting (clarified 2026-11-28)**: each budget owner chooses roll over or never roll
  over, by default and per category, and can change it at any time; unspent amounts not rolled over are
  suggested for goals or investing.
- **Starter rules and category template** are shared reference data maintained centrally and
  versioned separately from household data.

## Amendment from F06 (Investment Portfolio)

F06 adds the income group "Investment gains" (category "Realised gain") beside "Investment income"
(Dividend, Interest, Distribution) and the expense category "Charges not capitalised". Reports treat
"Investment gains" separately from salary and other income and leave it out of the savings rate by
default, because a realised gain is a change in the form of wealth, not earned income. The owner can
include it with a switch.
