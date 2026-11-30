# Truestead patterns

Layouts, page templates and state rules for the screens the specs describe. Components are in
[components.md](components.md); tokens are in [tokens/](tokens/).

## Grid and layout

| Breakpoint (token) | Width | Columns | Gutter (token) | Navigation |
|---|---|---|---|---|
| base | < 640 px | 4 | 16 px `space.gutter-mobile` | Topbar + bottom nav (5 items) |
| `sm` | ≥ 640 px | 4 | 16 px | Topbar + bottom nav |
| `md` | ≥ 768 px | 8 | 24 px `space.gutter-tablet` | Collapsed sidebar (64 px) |
| `lg` | ≥ 1024 px | 12 | 32 px `space.gutter-desktop` | Full sidebar (256 px) |
| `xl` | ≥ 1280 px | 12 | 32 px | Full sidebar; content max 1280 px (`size.content-max`) |

- **Base unit:** 4 px. All spacing uses `space.*` tokens.
- **Content width:** prose is capped at `size.reading-max` (720 px); forms are capped at 560 px.
- **Page anatomy:** Topbar → page header (title `heading-1`, one-line description, page actions) →
  content.
- **No horizontal page scroll** at any width. Wide tables scroll inside their own container, with
  the first column fixed.

## Responsive rules

- Design mobile first. Every task in the specs must be possible on a phone. The monthly close is
  optimised for desktop. [ASSUMPTION — from constitution V and F07 FR-023]
- **Below `md`:**
  - tables become stacked lists;
  - side-by-side figure cards stack;
  - drawers become bottom sheets;
  - the primary action moves into a sticky bottom bar.
- **Touch:** hit targets of at least 44 px (`size.touch-target-min`); no hover-only information.
- **Text** reflows at 320 px wide and at 200% zoom with nothing lost (WCAG 1.4.4, 1.4.10).

## Density modes

| Mode | Control height | Table row | Use |
|---|---|---|---|
| Comfortable (default) | 40 px | 48 px | Everyday use, mobile, first-time users |
| Compact | 32 px | 36 px | Monthly close, triage, reports on desktop |

Density is a per-user setting in the topbar menu, applied with `data-density="compact"` on
`<html>`. Touch targets never shrink below 44 px on touch devices, whatever the density.

## Page templates (screens from the specs)

### 1. Dashboard: the five questions (F07, `specs/010-net-worth-dashboard`)
```
Topbar: scope (Household ▾) · As of [30 Nov 2026 ▾] · Record
Header: "Your household at a glance" · freshness line
Row 1 (4 figure cards, 1 col mobile / 2 md / 4 lg):
  What you own · What you owe · Net worth · Available now
  each: hero figure, fact-status mix bar + legend, freshness, "See breakdown"
Row 2: Net worth over 12 months (line chart, 8 cols) · Saved this month (savings-rate card, 4 cols)
Row 3: Not counted yet (unknowns list) · Needs attention (stale accounts, uncategorised count)
Row 4: In six months (estimate), visually separated and labelled "Estimate"
Footer: "Not yet tracked: …" (F07 FR-009)
```
This is the primary screen. The proof is in
[`examples/dashboard.html`](examples/dashboard.html).

### 2. Record a transaction (F01 US1–US7, `specs/001-ledger-core`)
- Segmented control: Expense · Income · Transfer · Card payment · Split.
- **Form layout:** amount (money input), date, account, category, note.
- The "Show journal lines" disclosure updates live and shows the running difference.
- **Actions:** "Record" (primary) and "Save as draft".
- **Mobile:** full-screen sheet from the bottom-nav "Record" button.

### 3. Entry detail (F01 US2, US8)
- Plain-language summary, then figures.
- FactStatusBadge with history; source line; attachments and notes.
- Journal lines (collapsed).
- **Actions:** "Correct this entry" (opens a Dialog), "Recategorise".
- **Correction groups:** the original, reversal and replacement are shown as a linked timeline.

### 4. Import and review (F03 US1, US2, US9, `specs/004-statement-ingestion`)
- **Upload:** a drop zone, plus the account and month it covers.
- **Verification:** a stepper (Read → Check totals → Find duplicates → Post).
- **Failure:** a failed check shows an Alert ("Nothing was posted") and opens the review table, with
  the problem lines highlighted by icon + label.
- **Month status:** a grid of accounts × weeks with status icons.

### 5. Categorisation triage (F04 US2, `specs/005-categorisation-budgets`)
- **Layout:** two panes on lg and up. The queue table (compact density) is on the left; the
  selected item is in a non-modal drawer on the right.
- **Keyboard first:**
  - J/K move between items;
  - 1–9 pick a suggested category;
  - Enter accepts;
  - E opens the combobox.
- **Bulk:** select rows, then "Categorise 12 as…".
- **Target:** under 3 seconds per item (constitution V). The next item is focused automatically.

### 6. Accounts and reconciliation (F02, `specs/002-account-management`)
- **Account list:** a table of name, holder(s), responsibility, balance, last statement and fact
  mix.
- **Account page:** tabs for Entries, Statements (coverage map: months as a grid; missing months
  outlined with a "Missing" label) and Reconcile (statement balance vs ledger, with the difference
  highlighted and explained).

### 7. Bills and obligations (F10, `specs/008-bills-obligations`)
- **Default view:** a list grouped by due date (Overdue · This week · Later). Each row shows icon
  + label status ("Overdue by 2 days", "Paid · matched").
- **Calendar view:** optional.

### 8. Reports (F17, `specs/011-financial-reports`)
- A report picker, then a period selector with comparison, then a statement table (indented rows,
  subtotals in `figure` weight).
- Export buttons (Excel, PDF) require re-authentication (constitution X).

### 9. Assistant (F18, `specs/021-ai-financial-assistant`)
- Conversation in the reading width; input fixed at the bottom; processing-location label.
- See the AI-native patterns in [components.md](components.md#ai-native-patterns-only-those-the-specs-require).

### 10. Tenant page (F22 US10, `specs/019-property-management`)
- A standalone, minimal layout with no sidebar: amount due (bill breakdown table), payment methods
  set up by the owner, upload proof, and history.
- Footer: "Truestead by Diljot Singh". Whether the owner's name or branding also appears is an
  open question.

## Form validation

Based on Baymard (2024-01-09) and WCAG 3.3.

1. Validate a field when the user leaves it (on blur), never while they're typing. Exception:
   format masks for money.
2. Clear the error as soon as the field becomes valid.
3. On submit:
   - validate everything;
   - show an error summary at the top with links to the fields;
   - move focus to the summary.
4. Error text says what's wrong and how to fix it: "Enter an amount above ₹0.00", not "Invalid
   input".
5. Never clear what the user typed after an error.
6. Server errors (problem details) map to fields by `code` when possible; otherwise to the summary.
7. Ledger-specific: an unbalanced entry is explained with the difference ("off by ₹100.00") and can
   be saved as a draft (F01 US1).

## Empty, error and loading states

| State | Rule |
|---|---|
| **Loading** | Under 300 ms: show nothing. 300 ms–10 s: skeleton matching the layout. Over 10 s: Alert with Retry and what is still working |
| **Empty, first use** | Explain the value plus one primary action ("Add your first account") |
| **Empty, no results** | Say which filters are active plus "Clear filters" |
| **Empty, all done** | A success tone, never a sad illustration ("All caught up") |
| **Error, field** | Inline under the field (see validation) |
| **Error, section** | Alert inside the card or table, with Retry; the rest of the page keeps working |
| **Error, page** | Full-page message with what happened, what to do, and a reference code; never a stack trace |
| **Partial data** | Show what is known and list what is missing ("Not counted yet"). Never show ₹0.00 for unknown (constitution I) |
| **Offline (PWA)** | Banner "You're offline: showing data from 10:42". Recording is queued with a visible "Not yet saved" status |
| **Stale** | Freshness line in amber with icon: "Last statement 42 days ago" (F07 FR-008) |
