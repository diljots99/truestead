# Feature Specification: Migrate the app to the redesign prototype

**Feature Branch**: `feat/026-ux-redesign-migration`

**Created**: 2026-12-15

**Status**: Draft (clarifications resolved 2026-12-15 with owner-approved defaults: FR-016, FR-017, FR-018)

**Input**: User description: "Migrate the Truestead web app to the redesign prototype in `UX_RESEARCH_AND_DESIGN` (PR 86). Keep every screen and rule working, put the new navigation behind one switch, build shared parts first, then the main flows, then the rest. Separate screen-only work from work that needs new backend, and from things the prototype only pretends to do."

## Where things stand (what exists and what is missing)

This section is the starting point; the detail is in `research.md` of this feature.

**The prototype** (`UX_RESEARCH_AND_DESIGN/prototype/index.html`) is one offline page with invented data. It has 12 destinations (Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings), a phone bottom bar, a find-anything search, a marker for the current page, account pages that open on their transactions, one review queue, stacked rows on phones, undo instead of confirm, filter bars and date ranges on lists, an Insights page, a one-page Full picture report, owner, holder and payer on things, and a Users and access area with roles and a "preview as this person" view. Its "Where everything is" table gives all 140 screens of the app a new place; the list matches the app's 140 screens today with none missing.

**The app today** has all 140 screens, but they sit in one sidebar of 54 links with no marker for the current page, no navigation at all below 1024 px, no find-anything search, an account page that opens on the holder form, and three separate places to categorise. Reports 06 and 21 list the rest.

**Not carried over by the prototype**: the report says it is not user-tested, its screen-reader, phone, zoom and non-Chrome checks are not done, and its 48 to 80 score was set by its own author and not re-scored after round 2. Many pages are "laid out" (data and main action only), so the detailed rules of the current screens must be kept when each is moved.

**Needs new backend before the matching screen can be real**: net worth that includes loans, cards and investments (or says "Incomplete"); a payment that settles many bills fully or partly; a custom split of one bill between people; a fuel log, a service and repair log and cost of ownership for vehicles and appliances; a payer who differs from who bears the cost; screens for utility billing, meter readings, move-out settlement and rent matching (the backend has them, no screen calls them); and fine roles and access with checks on the server.

**Only simulated in the prototype**: the finer roles, scopes and "preview as"; saving drafts; reminders being sent; settling up creating a real transfer; export, save and share; month locking on older actions.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find my way on any device (Priority: P1)

As the owner, on a phone, a tablet or a laptop, I can reach every part of the app from a short list of 12 places, see which one I am in, and find any page or transaction by typing.

**Why this priority**: today there is no navigation below 1024 px and the sidebar is 54 links long. Everything else depends on being able to move around.

**Independent Test**: turn the new navigation on, open the app at 375 px and at 1280 px, and reach each of the 12 places and one screen inside each, using touch only and keyboard only.

**Acceptance Scenarios**:

1. **Given** the new navigation is on and the window is 375 px wide, **When** I open the app, **Then** a bottom bar shows Home, Review, Record, Bills and More, and More leads to every other place.
2. **Given** I am on any page, **When** I look at the menu, **Then** the place I am in is marked, for sighted users and screen-reader users.
3. **Given** I press Ctrl+K (or press the Find anything button), **When** I type part of a page name, an account name or a payee, **Then** I can open the page or the matching transactions with the keyboard alone.
4. **Given** I open an old address (for example `/triage` or `/payroll`), **When** the page loads, **Then** I land on that screen's new place and nothing is lost.

---

### User Story 2 - Switch on, check, and switch off (Priority: P1)

As the owner, I can turn the new design on for myself, compare it with the old one, and turn it off at once if anything is wrong, with no data change in either direction.

**Why this priority**: the redesign touches every page, and constitution Principle V says the app must work. A safe way back is what makes each later step cheap.

**Independent Test**: with the switch off the app is exactly as today; switch on, use it, switch off, and nothing recorded has changed.

**Acceptance Scenarios**:

1. **Given** the switch is off, **When** I use the app, **Then** pages, addresses and behaviour are the same as before this feature.
2. **Given** the switch is on, **When** I switch it off from the same place, **Then** the old design returns on the next page load and the data I entered is still there.
3. **Given** the switch is on for me, **When** another household member has it off on their device, **Then** each of us sees our own choice.

---

### User Story 3 - Review and categorise in one place (Priority: P2)

As the owner, I work through everything that needs my attention (uncategorised lines, transfers to confirm, missing statements) from one "To review" queue, one at a time or in bulk, with undo.

**Why this priority**: categorising is the most repeated job and is split over three screens today.

**Independent Test**: from the new queue, categorise one line, bulk-categorise ten, confirm a transfer and undo one action, and check the same results appear in Transactions.

**Acceptance Scenarios**:

1. **Given** there are uncategorised lines and open transfer proposals, **When** I open To review, **Then** both show in one queue with a count in the menu.
2. **Given** I categorise a line, **When** I choose Undo, **Then** the line returns to the queue unchanged.
3. **Given** I choose several lines, **When** I categorise them together, **Then** all get the category and the queue count drops by that number.

---

### User Story 4 - Account pages open on the transactions (Priority: P2)

As the owner, when I open a bank account, card or loan I see its transactions and balances first, and other things (who holds it, statements, UPI ids) a tab away.

**Why this priority**: the main job of an account page is its transactions; today the holder form comes first.

**Independent Test**: open a bank account, a card and a loan at 1280 by 800 px and see the transactions table without scrolling.

**Acceptance Scenarios**:

1. **Given** the new design is on, **When** I open an account, **Then** its transactions table with the balance column is visible without scrolling.
2. **Given** I want to change who holds the account, **When** I choose the Details tab, **Then** the holder editor opens there with the same rules as today.

---

### User Story 5 - Every old screen still works (Priority: P1)

As the owner, I can still do everything I could do before: all 140 screens, their rules and their data are reachable in the new design, and a check stops any release that loses one.

**Why this priority**: nothing may be removed (owner decision in the prototype's round 2).

**Independent Test**: run the screen-coverage check: every one of the 140 screens has a place in the new design, and each opens.

**Acceptance Scenarios**:

1. **Given** the new design is on, **When** I walk the "Where everything is" list, **Then** every entry opens the screen it names.
2. **Given** a screen is added or removed in a later change, **When** the checks run, **Then** they fail until the new design's list is updated.

---

### User Story 6 - The real money screens for Bills, Payments and Property (Priority: P3)

As the owner, I can pay several bills with one payment (fully or partly), see what was left over, and run my properties (tenants, rent, deposits, utilities, repairs, staff) from one Property place.

**Why this priority**: it needs new backend for payments, per-bill splits and utility screens, so it comes after the shell and the main flows.

**Independent Test**: record one payment that covers three bills, one of them partly, and see all three bills and the leftover update and add up.

**Acceptance Scenarios**:

1. **Deferred to the payments feature (needs a payment object, FR-013).** **Given** three bills are due, **When** I record one payment covering two in full and one in part, **Then** each bill shows what was paid, the part-paid bill shows what is left, and totals add up to the payment.
2. **Given** I open a property, **When** I choose Utilities, **Then** I can see meters and readings and issue a tenant bill, using the rules the backend already has.

---

### Edge Cases

- A person bookmarked an old address: it must still arrive at the right screen, including addresses with ids.
- The new design is on and a screen has not been moved yet: it still opens inside the new frame with a clear path back to its place, and is never a dead end.
- A phone user opens a wide table: rows stack (no sideways scroll of the whole page); figures are never cut off.
- Keyboard or screen-reader user: the current place, tabs and search results are announced; no part needs a mouse.
- The prototype shows something the app cannot do yet (for example a payment covering many bills): the screen says it is not available yet rather than pretending, until its backend work is done.
- A guest or family viewer opens the app: the menu shows only places they may open, and the server still refuses the rest (no change to who may see what in this feature).
- Totals that leave something out (for example loans not yet counted in net worth) say so next to the figure instead of showing a confident wrong number.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The app MUST offer the new navigation of 12 places (Record is an action button beside them, not a place) with the current place marked, and a bottom bar with a "More" place on screens narrower than 1024 px.
- **FR-002**: The new navigation MUST be turned on and off by one switch per person (kept per browser in this feature; a server-side setting that follows the person across devices is a later change), and with it off the app MUST behave exactly as today.
- **FR-003**: Every one of the app's existing screens MUST remain reachable in the new design, and old addresses MUST lead to the screen's new place.
- **FR-004**: A check MUST fail a release when any existing screen has no place in the new design.
- **FR-005**: Users MUST be able to find a page, an account, a payee or transactions by typing in a find-anything search that works with the keyboard alone.
- **FR-006**: Account, card and loan pages MUST open on their transactions and balances, with holders, statements and UPI ids in other tabs, keeping today's editing rules.
- **FR-007**: To review MUST combine uncategorised lines, transfer proposals and missing statements in one queue with single and bulk actions and an Undo.
- **FR-008**: Tables MUST show stacked rows on narrow screens with no sideways scroll of the page, and keep a contained scroll on wide ones.
- **FR-009**: Destructive or reversible actions that today ask for confirmation SHOULD act and offer Undo where the action is reversible, and MUST still confirm where it is not (for example permanent deletion).
- **FR-010**: List pages MUST offer search, a date range with presets (this month, last month, this quarter, this financial year, last 12 months, custom) and value filters, as one shared pattern; cards and totals MUST say when they do not follow the filter.
- **FR-011**: The new design MUST use the existing colours, fonts, spacing tokens and plain wording rules of `DESIGN_RULES.md`, and add no hard-coded colours.
- **FR-012**: Any total that leaves out recorded money (loans, cards, investments) MUST say what is missing next to the figure; once the backend includes them, the total MUST include them and match the sum of the pages.
- **FR-013**: Work that needs new backend (see "Where things stand") MUST be delivered as its own feature, each with its own spec, and this feature MUST NOT show a screen as working while its backend does not exist.
- **FR-014**: Each phase MUST ship on its own and leave the app working: shared parts, then To review and account pages, then Bills, Wealth and Records grouping, then refinement.
- **FR-015**: Each phase MUST meet the accessibility checks (automated checks clean, keyboard path, correct names and roles) before the next starts.
- **FR-016**: Payroll MUST keep its own top-level item in the sidebar (owner decision); the Accounts place MAY link to it from a Payslips tab so both routes lead to the same screens.
- **FR-017**: New-feature pages of the prototype (Insights, the one-page Full picture report, owner/holder/payer with "who owes whom", appliance and vehicle logs) are OUT of this migration; each is a separate later feature. The menu shows each only as a clearly marked "Coming soon" placeholder, never as a working page.
- **FR-018**: Fine-grained roles, scoped access and "preview as" are OUT of this migration (later feature). Today's owner, member and guest roles are kept unchanged, with the server checks as they are.

### Key Entities *(include if feature involves data)*

- **Place**: one of the 12 destinations, with its tabs and the screens under it; each existing screen belongs to exactly one place.
- **Screen map**: the list of old address, new place, and whether it is moved, laid out only, or waiting on backend work.
- **Design switch**: a per-person on/off choice for the new design.
- **Review item**: an uncategorised line, a transfer proposal or a missing statement shown in the queue.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From any page at 375 px, a person can reach any of the 12 places in at most two taps.
- **SC-002**: With the switch off, 100% of today's screens and addresses behave as before; with it on, 140 of 140 screens open from the new design.
- **SC-003**: The owner can turn the new design off and be back on the old one within one page load, with no recorded data changed.
- **SC-004**: Opening a bank account shows its transactions and balance column without scrolling at 1280 by 800 px.
- **SC-005**: Categorising from the new queue takes the same or fewer steps than today, and 10 lines can be categorised together in one action.
- **SC-006**: No page scrolls sideways at 320 px wide, and every release passes the automated accessibility checks on the moved pages.
- **SC-007**: The owner can find any page or any payee by name in under 10 seconds using search.
- **SC-008**: Every figure that leaves recorded money out says so beside it; zero figures present an incomplete total as complete.

## Assumptions

- The prototype is the agreed direction for navigation and layout; it was reviewed by its author only, not by users, so each phase is checked with the owner before the next.
- The design switch starts as an owner setting; making it the default and removing the old design is a later decision, after the owner has used the new one on real data.
- Today's colours, fonts and wording stay; the migration changes structure, not the visual language.
- Prototype pages marked "laid out" are moved with the rules of the current screens, not with the prototype's simplified behaviour.
- Backend gaps are separate features with their own specs and tests; the migration only shows them as "not available yet" until they exist.
- User testing results and usage measurement are planned in the research reports and are out of scope here.
- Single-key shortcuts will be checked against the accessibility rule on turning them off or remapping them before being added.
