# Truestead components

Built on **shadcn/ui + Radix primitives + Tailwind v4**, themed only through the tokens in
[`tokens/`](tokens/). Component tokens (`component.*` in `tokens.json`) are the first choice; semantic
tokens fill the gaps. Every component lists all eight states. "n/a" means the state cannot occur,
with the reason.

**Shared rules for every component:**
- **Focus:** keyboard focus shows a 2 px `border.focus` ring, offset 2 px (`component.focus-ring.*`),
  via `:focus-visible` only.
- **Disabled:** `opacity.disabled` (0.5) plus `cursor: not-allowed`, and `aria-disabled` where the
  control must stay focusable to explain why. Disabled controls are exempt from contrast, but must
  say why they are disabled, nearby or in a tooltip.
- **Loading:** an inline spinner (16 px) or skeleton, plus `aria-busy="true"` on the region. The
  control keeps its width.
- **Sizes:** comfortable 40 px control height (default) and compact 32 px (density mode). On touch
  layouts the hit area is never under 44 × 44 px (`size.touch-target-min`).

---

## Button
- **Purpose:** trigger an action.
- **Anatomy:** container, optional leading icon, label, optional trailing icon or spinner.
- **Variants:**
  - **primary:** `button.primary.*`, at most one per view.
  - **secondary:** outlined, `button.secondary.*`.
  - **ghost:** text-only, `bg.hover` on hover.
  - **danger:** `button.danger.*`, destructive actions only.
  - **link:** `text.link`, underlined on hover.
- **Sizes:** sm 32 px (`label` 14), md 40 px (default), lg 48 px (onboarding only).

| State | Treatment |
|---|---|
| Default | Token background, `label` text |
| Hover | `*-hover` background (100 ms, `easing.standard`) |
| Focus-visible | Focus ring |
| Active | `*-active` background (primary); no movement |
| Disabled | Opacity 0.5; reason in a tooltip |
| Loading | Spinner replaces the leading icon; label changes to the in-progress verb ("Recording…"); `aria-busy`; repeat clicks ignored (pairs with idempotency keys) |
| Error | n/a on the button; the error shows next to the form or in a toast |
| Empty | n/a: a button always has a label |

- **Accessibility:**
  - Native `<button>`; Enter and Space activate it.
  - Icon-only buttons are IconButtons.
  - Danger buttons that delete or unlock ask for confirmation (Dialog).
- **Do / don't:**
  - Do use verb labels ("Record expense").
  - Don't use "OK" or "Submit".
  - Don't put two primary buttons side by side.

## IconButton
- **Purpose:** a compact action with a universally understood icon (close, more, copy).
- **Anatomy:** square container (32 / 40 px), 20 px icon.
- **Variants:** ghost (default), secondary.

| State | Treatment |
|---|---|
| Default | Icon in `text.secondary` |
| Hover | `bg.hover`, icon `text.primary` |
| Focus-visible | Focus ring |
| Active | `bg.selected` |
| Disabled | Opacity 0.5 |
| Loading | Spinner replaces the icon |
| Error | n/a |
| Empty | n/a |

- **Accessibility:** `aria-label` is required (for example "Close dialog"), and the same text
  appears in a Tooltip. The hit area is at least 44 px on touch.
- **Don't:** use an IconButton for actions without a well-known icon.

## Input
- **Purpose:** single-line text, number, date or money entry.
- **Anatomy:** label (above), optional hint, field (`input.*`), optional prefix (₹) or suffix,
  error message (below).
- **Variants:** text, money (₹ prefix, `inputmode="decimal"`, right-aligned, formats on blur with
  Indian grouping), date, search (leading icon, clear button).
- **Sizes:** 40 / 32 px.

| State | Treatment |
|---|---|
| Default | `input.border` (≥ 3:1), placeholder in `input.placeholder` (never instead of a label) |
| Hover | Border `text.secondary` |
| Focus-visible | `input.border-focus` + ring |
| Active | Same as focus |
| Disabled | Opacity 0.5, `bg.surface-sunken` |
| Loading | Spinner in the suffix (for example, while checking a duplicate) |
| Error | `input.border-error`, alert icon + message below, linked with `aria-describedby`; `aria-invalid="true"` |
| Empty | Shows the placeholder hint, such as "0.00" |

- **Accessibility:**
  - Visible `<label for>`.
  - Hints and errors linked by `aria-describedby`.
  - Errors appear on blur and clear as soon as the field is fixed (Baymard).
  - Money input accepts digits, commas and one decimal point ("1,23,456.78" or "123456.78").
    Anything else, such as "1.5 lakh", is rejected with a clear message.
- **Don't:**
  - use floating labels;
  - validate while the user is still typing;
  - parse money with floats (use `decimal.js`).

## Textarea
- **Purpose:** multi-line notes (F01 notes, F18 questions).
- **Anatomy:** label, field (min 3 rows, auto-grows to 10), character count when a limit exists.

| State | Treatment |
|---|---|
| Default | `input.border`, at least 3 rows |
| Hover | Border `text.secondary` |
| Focus-visible | `input.border-focus` + ring |
| Active | Same as focus |
| Disabled | Opacity 0.5, `bg.surface-sunken` |
| Loading | n/a for typing; while saving a note, the Save button shows loading |
| Error | `input.border-error` + message; the count turns `status.danger.fg` ("12 over the limit") |
| Empty | Placeholder example ("Why did you correct this?") |

- **Accessibility:** label plus `aria-describedby` for the count. Enter inserts a newline; the
  assistant uses Ctrl/Cmd + Enter to send, which is announced in the hint.

## Select
- **Purpose:** choose one of up to about 10 known options (account type, frequency).
- **Anatomy:** label, trigger (value + chevron), listbox popover (`bg.surface-raised`,
  `elevation.popover`).

| State | Treatment |
|---|---|
| Default | Trigger styled like an Input |
| Hover | Border `text.secondary` |
| Focus-visible | Ring on the trigger |
| Active | Listbox open; current option highlighted with `bg.hover` |
| Disabled | Opacity 0.5 |
| Loading | Spinner in the trigger while options load |
| Error | As Input |
| Empty | Listbox shows "No options" with a hint |

- **Accessibility:**
  - Radix Select (role `combobox` + `listbox`).
  - Arrow keys move; type-ahead works; Enter selects; Esc closes and returns focus.
- **Don't:** use a Select for more than about 10 options; use a Combobox instead.

## Combobox
- **Purpose:** searchable choice from a long list (categories, accounts, payees).
- **Anatomy:** input with a typed filter, listbox with groups, optional "Create '…'" item.

| State | Treatment |
|---|---|
| Default | Input with a chevron; current value shown |
| Hover | Border `text.secondary` |
| Focus-visible | Ring on the input |
| Active | Listbox open; highlighted option `bg.hover`; suggested options numbered 1–9 |
| Disabled | Opacity 0.5 |
| Loading | "Searching…" row in the listbox |
| Error | As Input: `input.border-error` + message below |
| Empty | "No match for '…'" plus the create action when allowed |

- **Accessibility:**
  - `role="combobox"`, `aria-expanded`, `aria-activedescendant`.
  - Arrow keys, Enter, Esc.
  - Results count announced politely ("8 categories").
- **Truestead use:** the categorisation triage (F04) relies on this. Number keys 1–9 pick the
  suggested options, to meet the 3-second target.

## Checkbox
- **Purpose:** independent on/off choices; select rows.
- **Anatomy:** 16 px box (`radius.tag`), check or indeterminate mark, label.

| State | Treatment |
|---|---|
| Default | `border.input` box |
| Hover | Box border `text.secondary` |
| Focus-visible | Ring |
| Active | Checked: `action.primary` fill + `text.on-primary` mark |
| Disabled | Opacity 0.5 |
| Loading | n/a: changes are instant; bulk actions show loading on their button |
| Error | Group-level message (for example, "Choose at least one account") |
| Empty | n/a |

- **Accessibility:** native checkbox, or Radix with `role="checkbox"`; Space toggles; the label is
  clickable; hit area at least 24 px.

## Radio
- **Purpose:** one choice from 2–5 visible options (tax regime, reduce EMI vs tenure).
- **Anatomy:** 16 px circle, dot when selected, label; grouped in a fieldset with a legend.

| State | Treatment |
|---|---|
| Default | `border.input` circle |
| Hover | Circle border `text.secondary` |
| Focus-visible | Ring around the focused option |
| Active | Selected: `action.primary` ring + dot |
| Disabled | Opacity 0.5 |
| Loading | n/a: selection is instant |
| Error | Group-level message under the legend |
| Empty | n/a: a group always has options; one is preselected only when there is a safe default |

- **Accessibility:** `role="radiogroup"` with a legend; arrow keys move and select; Tab enters and
  leaves the group.

## Switch
- **Purpose:** a setting that takes effect immediately (period locking, notification channels).
- **Anatomy:** 36 × 20 px track, thumb, label, optional description.

| State | Treatment |
|---|---|
| Default (off) | Track `border.input` outline, thumb `text.secondary` |
| On | Track `action.primary`, thumb `stone.0`; label states the result ("Locking on") |
| Hover | Track darkens one step |
| Focus-visible | Ring |
| Active | Thumb slides (100 ms; none under reduced motion) |
| Disabled | Opacity 0.5 |
| Loading | Thumb shows a spinner while the setting saves; reverts with a toast on failure |
| Error | Toast plus revert |
| Empty | n/a |

- **Accessibility:** `role="switch"` with `aria-checked`; Space toggles.
- **Don't:** use a Switch inside forms that need a Save button. Use a Checkbox there.

## Badge
- **Purpose:** compact status or label.
- **Variants:**
  - neutral;
  - success, warning, danger and info (`status.*`);
  - **fact status:** Verified, Derived, Inferred, Unknown (`fact.*`, icon + word). Unknown has a
    dashed border.
- **Anatomy:** pill (`radius.badge`), 12–14 px icon, `caption` or `label` text.

| State | Treatment |
|---|---|
| Default | `*.bg` background, `*.fg` text, `*.border` 1 px |
| Hover | Only when interactive (opens history): `*.border` darkens; cursor pointer |
| Focus-visible | Ring (interactive badges only) |
| Active | n/a |
| Disabled | n/a |
| Loading | Skeleton pill 56 px |
| Error | Danger variant |
| Empty | n/a: a badge with no text is not rendered |

- **Accessibility:**
  - Always icon + text; colour is never the only signal.
  - Interactive badges are buttons ("Inferred, view status history").

## Avatar
- **Purpose:** identify household members and people (holders, tenants).
- **Anatomy:** circle 24 / 32 / 40 px, initials on a neutral background (no photos stored by
  default), optional role ring.
- **States:**
  - Default: initials in `text.secondary` on `bg.surface-sunken`.
  - Hover and focus-visible: only when it links to the person.
  - Active, Disabled and Error: n/a.
  - Loading: skeleton circle.
  - Empty: generic person icon.
- **Accessibility:** decorative avatars next to a name use `alt=""`. A standalone avatar has the
  person's name as its accessible name.

## Card
- **Purpose:** group a figure or a set of related content.
- **Anatomy:** container (`card.*`), header (title `heading-3`, optional action), body, optional
  footer (source, freshness).
- **Variants:**
  - **figure card:** label, hero figure, fact-status mix, freshness line, drill-down link.
  - **content card.**
  - **interactive card:** the whole card is a link.

| State | Treatment |
|---|---|
| Default | `card.bg`, `card.border`, `card.shadow` (light only; dark relies on the border) |
| Hover | Interactive only: border `border.default` |
| Focus-visible | Interactive only: ring around the card |
| Active | n/a |
| Disabled | n/a |
| Loading | Skeletons in place of the figure and lines; same height |
| Error | Inline Alert inside the card ("Couldn't load. Retry") |
| Empty | Empty State inside the card |

- **Accessibility:**
  - Card title is a heading.
  - An interactive card uses one link (title) stretched over the card; no nested interactive
    elements.
- **Don't:** nest cards, or use a card for a single line of text.

## Dialog
- **Purpose:** a focused task or confirmation that blocks the page (confirm a correction, unlock a
  period).
- **Anatomy:** scrim (`dialog.scrim`), panel (`dialog.*`, max 560 px), title, body, actions
  (primary right, cancel left), close IconButton.

| State | Treatment |
|---|---|
| Default | Open: scrim + panel (200 ms enter) |
| Hover | n/a (children handle it) |
| Focus-visible | Focus moves to the first field, or to the least destructive action |
| Active | n/a |
| Disabled | Primary action disabled until the form is valid, with a hint |
| Loading | Primary button loading; panel stays open |
| Error | Inline Alert at the top of the body; focus moves to it |
| Empty | n/a |

- **Accessibility:**
  - `role="dialog"` (or `alertdialog` for destructive confirms), `aria-modal`, labelled by the
    title.
  - Focus is trapped while open; Esc closes it unless it is mid-submit; focus returns to the
    trigger.
- **Don't:** open dialogs on page load, or stack dialogs.

## Drawer
- **Purpose:** a side panel for detail or editing without leaving the list (entry detail on the
  triage screen; filters on mobile).
- **Anatomy:** a right-edge panel (480 px on desktop; full-width bottom sheet on mobile), header
  with title and close, scrollable body, sticky footer actions.
- **States:**
  - Default, Focus-visible, Disabled, Loading and Error: as Dialog.
  - Hover and Active: n/a.
  - Empty: Empty State in the body.
- **Accessibility:** same as Dialog. A non-modal drawer (on wide triage screens) uses
  `role="complementary"` and doesn't trap focus.

## Toast
- **Purpose:** brief confirmation or a non-blocking failure ("Recorded. Undo").
- **Anatomy:** icon, message, optional action (Undo, Retry), close.
- **Variants:** neutral, success, warning, danger.

| State | Treatment |
|---|---|
| Default | Bottom-right (desktop), bottom (mobile); `bg.surface-raised`, `elevation.popover` |
| Hover | Pauses the auto-dismiss timer |
| Focus-visible | Ring on the action; F6 or a keyboard shortcut reaches the toast region |
| Active | n/a |
| Disabled | n/a |
| Loading | "Saving…" toast that updates in place to success or failure |
| Error | Danger variant; never auto-dismisses; offers Retry |
| Empty | n/a |

- **Accessibility:**
  - Region with `role="status"` (polite); errors use `role="alert"`.
  - Toasts stay at least 6 s, and longer if they contain an action (WCAG 2.2.1).
- **Don't:** put the only copy of important information in a toast. Errors also appear inline.

## Tooltip
- **Purpose:** a short supplementary label (icon names, exact figure behind "₹1.23 Cr", fact-status
  meaning).
- **Anatomy:** `tooltip.*` bubble, max 240 px, with an arrow.
- **States:**
  - Default: hidden.
  - Hover and focus-visible: shown after 300 ms (instantly on focus).
  - Active, Disabled, Loading and Error: n/a.
  - Empty: not rendered.
- **Accessibility:**
  - Trigger linked by `aria-describedby`.
  - Can be dismissed with Esc, and hovering over the tooltip itself keeps it open (WCAG 1.4.13).
  - Never the only place essential information lives; not used on touch-only controls.

## Popover
- **Purpose:** interactive floating content (date range, column chooser, status history).
- **Anatomy:** trigger, panel (`bg.surface-raised`, `elevation.popover`, `radius.card`).
- **States:**
  - Default: closed.
  - Hover: n/a.
  - Focus-visible: focus moves into the panel.
  - Active: open.
  - Disabled: trigger disabled.
  - Loading: skeleton content.
  - Error: inline Alert.
  - Empty: short empty text.
- **Accessibility:** Radix Popover. Esc closes it and focus returns to the trigger; outside click
  closes it.

## Tabs
- **Purpose:** switch between views of the same object (account: Entries · Statements ·
  Reconciliation).
- **Anatomy:** tab list (underline indicator in `action.primary`), panels.

| State | Treatment |
|---|---|
| Default | `text.secondary` label |
| Hover | `text.primary` |
| Focus-visible | Ring on the tab |
| Active (selected) | `text.primary` + 2 px indicator; `aria-selected` |
| Disabled | Opacity 0.5 with a reason in a tooltip |
| Loading | Panel skeleton |
| Error | Panel-level Alert |
| Empty | Panel Empty State |

- **Accessibility:**
  - `role="tablist"`, `tab` and `tabpanel`.
  - Arrow keys move between tabs; Home and End jump.
  - The selected tab is in the tab order.
- **Don't:** use tabs for sequential steps (use a stepper form), or exceed 6 tabs.

## Table
- **Purpose:** compare many records: entries, accounts, holdings, bills.
- **Anatomy:**
  - toolbar (search, filters, density toggle, bulk actions when rows are selected);
  - header (`table.header-bg`, sortable columns);
  - rows (`table.row-height`);
  - optional footer totals;
  - pagination.
- **Money columns:** right-aligned, tabular figures, sign shown ("+₹500.00" in `money.inflow`,
  "−₹450.00" in `money.outflow`).
- **Status columns:** fact-status Badge.

| State | Treatment |
|---|---|
| Default | Rows separated by `table.border` |
| Hover | Row `table.row-hover` |
| Focus-visible | Ring on the focused cell or row; arrow-key navigation in grid mode |
| Active | Selected rows: `table.row-selected` + checkbox |
| Disabled | Rows that can't be edited (locked period) show a lock icon + "Locked" |
| Loading | 5 skeleton rows at the current density; header stays visible |
| Error | Alert in place of the rows + Retry; filters stay usable |
| Empty | Empty State: "No entries match these filters" + "Clear filters"; or the first-use empty state |

- **Sort:**
  - Header buttons show `aria-sort`, with an arrow icon and text for the screen reader.
  - Default sort is date, newest first.
- **Pagination:** cursor-based ("Show 50 more", plus "Rows per page"), matching the API's cursor
  pagination. The total count is shown when known.
- **Density:** comfortable (48 px) / compact (36 px), remembered per user.
- **Mobile:** below 768 px each row becomes a stacked list item: primary field, amount, status.
- **Accessibility:**
  - Real `<table>` with `<th scope>`.
  - A caption or `aria-label` names the table.
  - Selection checkboxes are labelled with the row ("Select Groceries ₹450.00, 3 Nov").

## Sidebar + Topbar navigation
- **Purpose:** move between areas (Dashboard, Record, Accounts, Review, Bills, Reports, Assistant,
  Settings).
- **Anatomy:**
  - **Sidebar** (`nav.sidebar-*`, 256 px, collapsible to 64 px icons): logo, primary links grouped
    by the build stages, footer with the user menu.
  - **Topbar** (`nav.topbar-height` 56 px): page title or breadcrumbs, scope switcher (household or
    member), as-of date, theme toggle, quick "Record" button.
  - **Mobile:** the topbar plus a bottom navigation of 5 items; the rest sit in a menu drawer.

| State | Treatment |
|---|---|
| Default | Link `text.secondary` with an icon + label |
| Hover | `bg.hover`, `text.primary` |
| Focus-visible | Ring |
| Active (current page) | `nav.item-active-bg` + `nav.item-active-fg` + `aria-current="page"` |
| Disabled | Features not yet built are hidden, not disabled |
| Loading | Counts (such as "12 to review") show a skeleton dot |
| Error | n/a (page-level errors belong to the page) |
| Empty | n/a |

- **Accessibility:**
  - `<nav aria-label="Main">`.
  - A skip link ("Skip to content") is the first focusable element and works.
  - Collapsed icons keep their accessible names and Tooltips.

## Breadcrumbs
- **Purpose:** show the location in deep areas (Accounts › HDFC Savings › Statement Oct 2026).
- **States:**
  - Default: links in `text.link`; the current page is plain text with `aria-current="page"`.
  - Hover: underline. Focus-visible: ring.
  - Active, Disabled and Error: n/a.
  - Loading: skeleton segment.
  - Empty: hidden on top-level pages.
- **Accessibility:** `<nav aria-label="Breadcrumb">` with an ordered list; separators are
  `aria-hidden`.

## Form layout
- **Purpose:** consistent structure for every data-entry form (record transaction, add account,
  add loan).
- **Anatomy:**
  - single column, max 560 px;
  - field groups with headings;
  - labels above fields;
  - optional fields marked "(optional)" rather than required fields marked with "*";
  - the "Show journal lines" disclosure (F01);
  - sticky action bar on mobile (primary + secondary).

| State | Treatment |
|---|---|
| Default | Fields empty or prefilled with clear defaults (today's date, last-used account) |
| Hover / Focus-visible / Active | Per field |
| Disabled | Whole form read-only for locked periods: Alert at the top explains why |
| Loading | Submit button loading; fields stay editable but the submit is single-flight |
| Error | Error summary at the top ("2 fields need attention", with links to each) + inline errors; focus moves to the summary |
| Empty | n/a |

- **Accessibility:**
  - `<form>` with a heading.
  - Group related fields with `<fieldset>` + `<legend>`.
  - Error summary uses `role="alert"`.
  - Never time out a form.

## Alert
- **Purpose:** an inline, persistent message about a page or section (stale data, failed
  verification, locked period).
- **Variants:** info, success, warning, danger (`status.*`), always with an icon + a title + a
  sentence + an optional action.
- **States:**
  - Default: shown.
  - Hover: n/a. Focus-visible: on its action.
  - Active and Disabled: n/a.
  - Loading: n/a.
  - Error: the danger variant.
  - Empty: not rendered.
  - Dismissible alerts remember their dismissal per item.
- **Accessibility:** `role="alert"` only for errors appearing after an action; otherwise
  `role="status"` or static content.

## Skeleton
- **Purpose:** placeholder that keeps the layout stable while data loads.
- **Anatomy:** `bg.surface-sunken` blocks matching the final shapes.

| State | Treatment |
|---|---|
| Default | Static blocks |
| Hover | n/a: not interactive |
| Focus-visible | n/a: never focusable |
| Active | n/a |
| Disabled | n/a |
| Loading | This is the loading state: one gentle pulse per 1.5 s; none under reduced motion |
| Error | n/a: replaced by an Alert with Retry after about 10 s |
| Empty | n/a: replaced by the Empty State when data arrives empty |

- **Accessibility:** the container has `aria-busy="true"` and a visually hidden "Loading
  dashboard" text; skeleton blocks are `aria-hidden`.
- **Don't:** show a skeleton for more than about 10 s. Switch to an Alert with Retry.

## Empty State
- **Purpose:** explain why there's nothing here and what to do next.
- **Anatomy:** small line illustration (optional), title, one sentence, primary action, optional
  secondary link.
- **Variants:**
  - **first use:** "Add your first account";
  - **no results:** "Clear filters";
  - **nothing to do:** a success tone, "All caught up: nothing to categorise".
- **States:**
  - Default: shown.
  - Hover and Focus-visible: on its actions.
  - Active, Disabled and Error: n/a.
  - Loading: replaced by Skeleton.
  - Empty: this is the empty state.
- **Accessibility:** the title is a heading; the illustration is `aria-hidden`.

---

## Truestead-specific components

### Money
- **Purpose:** display an amount correctly everywhere.
- **Anatomy:** sign, ₹, Indian-grouped figure, decimals, optional "(estimate)" label.
- **Rules:**
  - Tabular figures.
  - Inflow shows "+" in `money.inflow`; outflow shows "−" (U+2212) in `money.outflow`.
  - Unknown amounts show the word "Unknown" in `money.unknown` with a dashed underline linking to
    why.
- **States:**
  - Default: as above.
  - Hover: Tooltip with the exact value for abbreviated amounts.
  - Focus-visible: ring (when it links to its entries).
  - Active and Disabled: n/a.
  - Loading: skeleton of the same width.
  - Error: "Couldn't calculate" + reason.
  - Empty: "Unknown".
- **Accessibility:**
  - Screen readers hear "minus 450 rupees" or "plus 500 rupees", via visually hidden text or
    `aria-label`.
  - Never rely on colour for the sign.

### FactStatusBadge
- A Badge variant bound to `fact.*`, with icon + word, opening the status history in a Popover.
- Covers constitution Principle II and F07 US3.

| State | Treatment |
|---|---|
| Default | `fact.<status>.bg/fg/border` + icon + word; Unknown uses a dashed border |
| Hover | Border darkens one step; cursor pointer |
| Focus-visible | Ring |
| Active | Popover open with the status history (date, status, reason, evidence link) |
| Disabled | n/a: the badge is always readable |
| Loading | Skeleton pill 56 px; history Popover shows a skeleton list |
| Error | Badge still shows the last known status; the Popover shows "Couldn't load history" + Retry |
| Empty | n/a: every entry has a status (constitution II) |

- **Accessibility:** a button named "Inferred, view status history"; the Popover is labelled
  "Status history".

### ShareEditor
- **Purpose:** record who legally holds an account and who bears it, as percentages that must each
  add up to 100%. New component (F02 research R16): a Table row cannot show a running-sum rule with
  an inline error.
- **Anatomy:** a row per person (Select for the person, Input for the legal %, Input for the
  responsibility %, a "Remove" icon button), "Add a person", a live total line for each column, an
  effective-date Input, and an optional reason Input.
- **Rules:**
  - Percentages are typed as text ("33.333334"); the editor never turns them into floating-point
    numbers.
  - Each column shows its total as words and an icon: "Legal shares add up to 100%" with a check, or
    "Legal shares add up to 90%: add 10%" with a warning. Colour is never the only signal.
  - Responsibility starts equal to legal and follows it until the person edits it.
  - A person can appear once.

| State | Treatment |
|---|---|
| Default | Rows, totals line for each column, "Add a person" |
| Hover | Row background `hover`; Remove icon darkens |
| Focus-visible | Ring on the focused control; focus moves to the new row's person Select when a row is added |
| Active | Pressed button treatment on Add and Remove |
| Disabled | Controls disabled with `text.disabled`; totals still shown (the viewer may not change holders) |
| Loading | Rows replaced by a skeleton of the same height while people load |
| Error | A total that is not 100% shows the warning text under its column and `aria-invalid` on the inputs; a server refusal appears in an Alert above the rows |
| Empty | One blank row and the text "Add the first holder" |

- **Accessibility:** every input has a visible label (the person's name or "Person 1 legal %"); the
  totals line is `role="status"` so a change is announced; Remove is named "Remove Asha".

### CoverageMap
- **Purpose:** show which months of an account have a statement, and how far each has got. New
  component (F02 research R16): no existing component is a calendar-shaped status grid.
- **Anatomy:** a list of month cells (two columns on a phone, up to four on a desktop). Each cell
  has the month ("Apr 2026"), an icon, the state in words, and for a partly covered month the days
  not covered. A gap cell can be a link to where it is fixed.
- **Rules:** colour never carries the state alone; the icon and the words always do.

| State | Icon and words | Colour family |
|---|---|---|
| Reconciled | check circle, "Reconciled" | success |
| Received, not reconciled | document, "Received, not reconciled" | info |
| Reconciliation broken | warning triangle, "Reconciliation broken" | danger |
| Missing | crossed circle, "Missing" | danger |
| Partly covered | dotted circle, "Partly covered" and "Not covered: 1 Oct 2026 to 14 Oct 2026" | warning |
| Not due yet | clock, "Not due yet" | neutral |
| Not applicable | dash, "Not applicable" (before opening or after closing, or statements not expected) | muted |

| Interaction state | Treatment |
|---|---|
| Default | Cells as above |
| Hover | A linked cell underlines its text |
| Focus-visible | Ring on a linked cell; plain cells are not focusable |
| Active | Pressed treatment on a linked cell |
| Disabled | n/a: a cell is information, not a control |
| Loading | Skeleton of the same height (the page shows one while the data loads) |
| Error | The page shows an Alert instead of the grid |
| Empty | "No months to show yet." |

- **Accessibility:** the grid is a list with an accessible name; each cell reads as "Apr 2026,
  Missing"; linked cells are reached with Tab and opened with Enter.

### UtilisationBar (F19)
- **Purpose:** show how much of a credit card's limit is in use. New component (F19 research R15):
  no inventory component shows a share of a limit against a household threshold. It is built from
  tokens only; `BillStatusBadge`, `EmiPlanCard`, `CardCostTable` and `PointsChain` are compositions of
  inventory components (Badge, Card, Table, Alert) and are not new components.
- **Anatomy:** a bar (`role="progressbar"`, named "<card> utilisation") with the share in words under
  it ("45.00% in use"). Over the household threshold (default 30%, a household setting) a warning icon
  and the words "Over your 30% mark" are added: colour is never the only signal.
- **Rules:** an unknown limit is shown as the word Unknown with the reason, never as 0% and never as
  an empty bar; the bar stops at the end of its track when use is over the limit.

| Interaction state | Treatment |
|---|---|
| Default | Bar in `series-1` with the share in words |
| Over threshold | Bar in `warning-icon`, warning icon and "Over your N% mark" |
| Unknown limit | Help icon and "Unknown: the limit of <card> isn't recorded, so it is left out of your overall figure." |
| Loading | A bar-height placeholder with `role="status"` and the name "Loading <card> utilisation" |
| Error | A sentence in `danger-fg`: "Couldn't load how much of <card> is in use. Try again in a moment." |
| Hover, Focus-visible, Active, Disabled | n/a: it is information, not a control |
| Empty | n/a: a card always has a state; no limit is the Unknown state |

- **Accessibility:** `aria-valuenow` holds the capped percentage and `aria-valuetext` says "45.00
  percent of the limit in use"; the over-threshold words are plain text, not tooltip-only.

### MaskedNumber
- **Purpose:** show an account number as `••1234` and reveal the full number only after the person
  confirms it is them. New component (F02 research R16): no inventory component holds a secret or
  ties an action to re-authentication, and FR-035 needs one consistent, testable way to do both.
- **Anatomy:** the masked text, a "Show full number" button, and when revealed the full number, a
  "Copy" button and a visible countdown.
- **Rules:**
  - The full number is shown for 30 seconds, then masked again; leaving the page masks it.
  - It is never written to storage, the URL, the page title or logs.
  - Pressing "Show full number" asks the server; if the person has not confirmed their identity
    recently, the server says so and the component links to the confirm-it's-you step.

| State | Treatment |
|---|---|
| Default (masked) | `••1234` in `font-mono` and a "Show full number" button |
| Hover | Button hover treatment |
| Focus-visible | Ring on the button |
| Active | Pressed button treatment |
| Disabled | The button is hidden and the reason is given as text ("Only the owner or a legal holder can see the full number") |
| Loading | Button shows "Checking…" and `aria-busy` |
| Revealed | The full number, "Hides in 24 seconds" counting down, and Copy; "Copied" confirms |
| Error | A short message as text: "Confirm it's you to see the number" with a link, or "You have seen the maximum number of account numbers this hour" |
| Empty | "No number recorded" (never a placeholder number) when only the last four are known, or "Last 4 digits only" |

- **Accessibility:** the countdown is not announced every second; a single `role="status"` message
  says "Number shown for 30 seconds" and another "Number hidden". The number can be selected and
  copied with the keyboard.

### Freshness line
- **Purpose:** caption text under a figure.
- **Examples:** "As of 30 Nov 2026 · 2 accounts stale", with an amber warning icon when stale
  (over 35 days, per F07 FR-008).

| State | Treatment |
|---|---|
| Default | `caption`, `text.muted`, clock icon |
| Hover | Only when it links to the stale accounts: underline |
| Focus-visible | Ring on the link |
| Active | n/a |
| Disabled | n/a |
| Loading | Skeleton line 160 px |
| Error | "Freshness unknown" in `text.muted` with a question icon |
| Empty | n/a: always shows the as-of date |

- **Accessibility:** a stale state is conveyed by the word "stale" or "need a newer statement",
  not only by the amber colour.

### UploadDropzone (F09)
- **Purpose:** add one or many files to the document vault, by drag, picker or camera. Needed
  because no inventory component shows per-file progress and per-file results for a batch.
- **Anatomy:** drop area with icon and instruction, "Choose files" button, list of files each with
  name, size, a status icon plus word, a progress bar while sending, and a Retry or Remove button.
- **Rules:**
  - Up to 4 files send at once and up to 50 per batch; the rest wait in the list.
  - Status is always an icon plus a word, never colour alone.
  - Refusals say why in plain words ("That is a program, not a document").
- **States:**
  - Default: dashed `border.default`, instruction text.
  - Hover: `bg.hover`.
  - Drag-over: `border.focus` solid, "Drop to add".
  - Focus-visible: ring on the area and the button.
  - Active: n/a (the button has its own).
  - Disabled: opacity 0.5; says why ("Only the owner can add documents").
  - Loading (uploading): per-file progress, `aria-busy`.
  - Error: per-file "Not stored" with the reason and Retry; quarantined files say "Blocked: unsafe
    file" and keep no content.
  - Stored: tick icon and "Stored"; "Already in your vault" for a duplicate, with a link to it.
- **Accessibility:** the area is a labelled button; results are announced in a polite live region.

### DocumentViewer (F09)
- **Purpose:** read a stored document page by page in the app, on desktop and phone. Needed because
  pages are server-rendered images fetched with a short-lived token, which no inventory component
  does.
- **Anatomy:** toolbar (page number, previous, next, zoom, Download), page image, thumbnail strip on
  wide screens.
- **Rules:**
  - Pages are fetched as blobs with the view token header; nothing is cached by the browser.
  - The next page is prefetched. Text containers around the viewer set `dir="auto"`.
- **States:**
  - Default: first page at fit-width.
  - Hover: toolbar buttons use their own hover.
  - Focus-visible: ring on the toolbar and the page region; arrow keys change page.
  - Active and Disabled: previous is disabled on page 1, next on the last page, with a reason.
  - Loading: skeleton the size of the page; `aria-busy`.
  - Error: "Couldn't show this page" with Retry and a Download link.
  - Locked: "This file is password protected" with the unlock action.
  - Re-authentication needed: prompt before any page loads.
  - Not viewable: "This file type can't be shown here" with Download.
- **Accessibility:** each page image has alt text "Page N of M of <document title>"; zoom is
  reachable by keyboard.

### ReviewSplitView (F03)
- **Purpose:** check what was read from a statement against the statement itself, and correct a value
  with a reason. Needed because no inventory component shows a table of read lines beside the original
  page with a highlighted box on it.
- **Anatomy:** a lines table (number, date, narration with any UPI parts, amount with sign, status), a
  correction form for the chosen line, and the `DocumentViewer` with an overlay box on the chosen line.
- **Rules:**
  - Composed from Table, Input, Button and `DocumentViewer`; it adds only the pairing and the overlay.
  - The overlay is drawn with tokens (`border-action-primary`, `bg-selected`) and is `aria-hidden`: the
    chosen row, not the box, carries the meaning.
  - A correction always asks "Why is it being corrected?"; the amount is shown with its sign and "+" or
    "-" words, never colour alone. A line where the balance first breaks is marked "Breaks here".
  - Stacks on a phone: the lines first, the page below.
- **States:**
  - Default: lines listed, nothing chosen, the page at fit-width.
  - Hover: row actions use their own hover.
  - Focus-visible: ring on each row button and on the form fields.
  - Active: the chosen row has `aria-pressed` and a selected background.
  - Disabled: "Save correction" is disabled until there is an amount and a reason; no correction form on a
    posted import.
  - Loading: skeleton lines while the import is read.
  - Error: the correction's problem in plain words under the form, with the previous value kept.
  - Empty: "No lines were read from this file" with the review reason and its action.
- **Accessibility:** the table has a caption and header cells; the chosen line is announced through
  `aria-pressed`; keyboard users reach every line and the form without the pointer.

---

## AI-native patterns (only those the specs require)

| Pattern | Required by | Spec |
|---|---|---|
| Assistant conversation (question, answer, follow-up) | F18 US1, US5 | Conversation list, message bubbles; the user's message is right-aligned plain text; the answer is left-aligned on `bg.surface` |
| **Interpretation line** | F18 FR-003 | Every answer starts with "I read this as: Groceries, 1–30 Nov 2026, whole household", which the user can edit and re-ask |
| **Inline citation** | F18 FR-002 | Each figure in an answer is a link chip ("₹8,430.00 ↗") opening the computation and its records; a "Sources" list follows the answer. Citations never point outside Truestead |
| **"Not in the data" answer** | F18 FR-004 | Neutral Alert style, naming what's missing and the date range covered; never styled as an error |
| **Processing-location label** | F18 FR-012 | Caption under each answer: "Answered on your server" or "Answered by <provider> (names masked)" with an info icon |
| **Declined-action answer** | F18 FR-006 | States that the assistant is read-only and links to the screen where the owner can act |
| **Clarifying question** | F18 FR-014 | The answer offers 2–4 option chips (radio semantics) instead of guessing |
| **Suggestion awaiting confirmation** | F03 FR-009a–g; F04 US1 | Suggested values (category, parsed field) show a "Suggested" label with the source (Rule, Reader, Assistant), confidence in words ("high"), and Accept / Change actions. Nothing is posted until the owner accepts |
| **Streaming answer** | Optional (F18 doesn't require it) | If the backend streams, render the text progressively inside an `aria-live="polite"` region that announces only when the answer is complete; show a Stop button |
| Feedback buttons | **Not included** | No spec requires them (F18 FR-016 uses a maintained reference set instead) |

- **States for the conversation:**
  - **Default:** history.
  - **Loading:** "Looking at your data…" with a skeleton answer.
  - **Error:** "The assistant isn't available right now", with a Retry button and the
    processing-location fallback from F18 FR-012.
  - **Empty:** the first-use panel, with 3 example questions drawn from the owner's own data
    areas.
  - **Disabled:** shown until the owner picks a processing mode (F18 FR-010): "Choose where your
    questions are processed to turn the assistant on".
- **Accessibility:**
  - Message list is `role="log"`.
  - Each answer is a landmark-free article with a heading ("Answer").
  - Citations are real links.
  - The input has a label; send is Ctrl/Cmd + Enter.

---

## BudgetMeter (F05)
- **Purpose:** show one budget against its actual for a period.
- **Anatomy:** category label, a bar with the plan as an outlined track and the actual as a filled bar
  (plan and actual are told apart by shape and by the words "Plan" and "Actual", never by colour alone),
  a remaining or overspent line of text, and a status icon with a word.
- **Tokens:** `bg.surface`, `border.default`, `status.warn.*` at the warning threshold, `status.danger.*`
  when over budget; the over-budget state also shows an icon and the word "Over".

| State | Treatment |
|---|---|
| Default | Bar below the warning threshold; "₹X left" |
| Hover | `bg.hover` on the row; the figures tooltip shows plan, actual, carry-in |
| Focus-visible | Focus ring on the row link to the transactions drill-down |
| Active | `bg.active`; no movement |
| Disabled | n/a on the meter; a budget in a locked past period reads as static text |
| Loading | Skeleton bar and text, `aria-busy="true"` |
| Error | "Couldn't load this budget" with Retry |
| Empty | "No budget set. Set one" link (no bar) |
| Over budget | Danger bar, alert icon, "Over by ₹X" |

- **Accessibility:** `role="meter"` with `aria-valuenow`, `aria-valuemin`, `aria-valuemax` and a text
  alternative of plan, actual and remaining.

## TriageCard (F05)
- **Purpose:** decide one uncategorised or suggested line in a few seconds.
- **Anatomy:** date, description, amount, the payee, a suggested category with its reason and confidence
  in words, up to five ranked category choices, a type-ahead combobox, and actions Accept, Skip, Split,
  Transfer, Undo.
- **Keyboard:** `Enter` accepts the suggestion, typing filters categories, `S` skips, `T` hands to
  transfer matching, `K` splits, `Z` undoes the last decision.

| State | Treatment |
|---|---|
| Default | Line facts and the suggestion, if any |
| Hover | `bg.hover` on choices |
| Focus-visible | Focus ring on the active control; the card itself is focusable |
| Active | Pressed choice uses `*-active`; saving is optimistic |
| Disabled | Locked-period lines: read-only with "This month is locked" |
| Loading | Skeleton while the next page prefetches (when 10 items remain) |
| Error | "Couldn't save. Try again" inline, the line stays in the queue |
| Empty | "Nothing left to categorise" with the month total |

- **Accessibility:** the card is a `region` named by the description; saved decisions are announced in an
  `aria-live="polite"` region with a five-second Undo.
