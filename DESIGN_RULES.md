# DESIGN_RULES.md

**Every AI agent (and human) building UI for Truestead must follow this file.** It is short on
purpose. The details are in:
- [design-system/components.md](design-system/components.md)
- [patterns.md](design-system/patterns.md)
- [accessibility.md](design-system/accessibility.md)
- [brand guidelines](docs/brand/brand-guidelines.md)

## 1. Tokens only

- Use token names, never raw values. Colours, spacing, radius, shadows, durations and font sizes
  come from [`design-system/tokens/`](design-system/tokens/).
  - **Tailwind:** `bg-surface`, `text-fg-secondary`, `border-line-input`, `bg-action-primary`,
    `text-money-inflow`, `rounded-card`, `shadow-popover`, `p-4`.
  - **CSS:** `var(--ts-color-text-primary)`.
- **Banned in UI code:**
  - hex, `rgb()` or `hsl()` literals;
  - Tailwind palette classes such as `bg-teal-700` or `text-gray-500`;
  - arbitrary values such as `p-[13px]` or `text-[#333]`;
  - inline `style` colours.
- **Need a value that doesn't exist?** Stop and propose a token in the design-system spec. Don't
  invent one in place.
- **Never edit `theme.css`, `tailwind.css` or `figma-variables.json` by hand.** They are generated
  from `tokens.json`.

## 2. Reuse components before creating new ones

**Inventory** (shadcn/ui + Radix, themed by tokens):
- **Controls:** Button, IconButton, Input, Textarea, Select, Combobox, Checkbox, Radio, Switch.
- **Display:** Badge, Avatar, Card.
- **Overlays:** Dialog, Drawer, Toast, Tooltip, Popover.
- **Structure:** Tabs, Table, Sidebar + Topbar, Breadcrumbs, Form layout, ListFilterBar, DatePresetSelect, PageHeader, SectionCard, StatTile, StatusChip, ActionList, StatGrid, KeyValue, ProtoCard, ProtoTable, NotAvailableYet, LinkButton, SubTabs, BackLink.
- **Charts** (`components/charts`, plain SVG on the series tokens, each with a text alternative and
  a table view): LineChart, ColumnChart (grouped or stacked), HBars, SplitBar, ShareBar.
- **Feedback:** Alert, Skeleton, Empty State.
- **Truestead-specific:** Money, FactStatusBadge, Freshness line.
- **Assistant patterns:** conversation, interpretation line, inline citation, "not in the data",
  processing-location label, clarifying question, suggestion awaiting confirmation.

**Order of preference:**
1. An existing Truestead component.
2. A shadcn/ui component themed with tokens.
3. A composition of 1 and 2.
4. A new component. Only with a written reason in the plan, and it must specify all eight states.

## 3. Voice and microcopy

- **Style:**
  - Sentence case.
  - Plain words: "Money you owe", not "Liabilities". Accounting terms only behind "Show journal
    lines".
  - Verb buttons: "Record expense", "Correct this entry". Never "OK" or "Submit".
- **Money:**
  - Always written as ₹1,23,450.00, with Indian grouping and two decimals in detail views.
  - Use "−" (U+2212) for money out and "+" for money in.
  - Never write "₹0.00" for something unknown. Write "Unknown" and say why.
- **Dates:** "30 Nov 2026".
- **Errors:** say what happened and what to do next. Never blame the user, and never show raw
  error codes alone.
- **Guidance:** forecasts, scores and assistant answers carry a label ("Estimate", "Suggested")
  and their assumptions.
- **Copy:** reuse the microcopy library in the brand guidelines §2.

## 4. Banned patterns

- Colour as the only signal: red/green amounts without signs, status dots without words.
- Red for ordinary spending. Red means errors, overdue items or destructive actions only.
- Purple or blue gradients, glassmorphism, neon glows, or decorative blobs. In short, the generic
  "AI app" look.
- Fonts other than IBM Plex Sans, Source Serif 4 and IBM Plex Mono.
- Animated count-up numbers, auto-playing carousels, parallax, or looping animations.
- Placeholder text used as a label; floating labels; validation while the user is still typing.
- Modals on page load; stacked dialogs; toasts as the only copy of important information.
- Charts:
  - dual-axis charts;
  - rainbow palettes;
  - more than 5 categorical series (more than 3 in scatter-type charts);
  - charts without a table view.
- `div` or `span` click handlers instead of buttons or links; positive `tabindex`; removing focus
  outlines.
- Anything that initiates a payment or changes records from a guidance or assistant surface
  (constitution VI).
- Real financial data in examples, stories, screenshots or tests. Use the anonymised seed
  household only.
- Crediting AI tools as authors anywhere (see `CLAUDE.md`).

## 5. Pre-ship UI checklist

Run this before calling any UI task done, and report the result in the task or PR.

- [ ] Only tokens and listed components used. No raw values (search the diff for `#`, `rgb(`, `px]`).
- [ ] Every state is built: default, hover, focus-visible, active, disabled, loading, error, empty.
- [ ] Light **and** dark mode checked; comfortable **and** compact density checked.
- [ ] Mobile (375 px) and desktop (1280 px) checked; no horizontal page scroll; 200% zoom works.
- [ ] Keyboard only: every action reachable; focus visible and not hidden; Esc closes overlays.
- [ ] Screen reader: labels, headings, table headers and live announcements make sense; money
  reads correctly.
- [ ] Colour is never the only signal; meaning survives a greyscale view.
- [ ] axe-core run shows zero violations.
- [ ] Copy follows the voice rules; money and dates are formatted correctly; unknowns are not
  shown as zero.
- [ ] Reduced motion respected; no animation longer than 300 ms.
- [ ] Charts: validated palette order, legend + direct labels, table view, no dual axis.
- [ ] Matches the page template in `design-system/patterns.md`, or the deviation is explained.
