# Truestead brand guidelines

**Version:** 0.1 (draft) · **Date:** 2026-12-01 · **Owner:** Diljot Singh

How Truestead looks, sounds and behaves. The tokens in
[`design-system/tokens/tokens.json`](../../design-system/tokens/tokens.json) are the source of truth
for every value here; if this page and the tokens disagree, the tokens win. A visual, standalone
version of these guidelines is [`brand-guidelines.html`](brand-guidelines.html) (open it in a browser). Inferences from the
repository are marked **[ASSUMPTION — from file]**.

## 1. Foundation

**Mission.** Give every household one honest book of its money, so decisions rest on facts
anyone can check.

**Positioning statement.** For Indian households who want to know exactly where they stand,
Truestead is the self-hosted book of record that proves every number. Unlike budgeting apps that
guess and aggregate, Truestead shows where each figure came from, says plainly what it doesn't know,
and never moves money or sells you anything.
[ASSUMPTION — from `.specify/memory/constitution.md` Principles I, II, VI, X]

**Audience.**
- **Primary: the household owner.** Manages the family's money, isn't an accountant, and closes the
  month in under 30 minutes on a laptop. Checks on a phone in between.
  [ASSUMPTION — from constitution V; `specs/010-net-worth-dashboard/spec.md` FR-023]
- **Secondary:** household members who see only their own accounts (F01 FR-040a), and tenants who
  see only their page (F22 US10).

**Brand promise.** *Every number, proven. Every unknown, shown.*

**The name.**
- **True:** facts that are accurate and provable (constitution II).
- **Stead:** from *homestead*, the household; and *steadfast*, steady and dependable.

Three brand ideas the name supports:

| Idea | Expression | Verdict |
|---|---|---|
| **The proven home** | A home's finances held in one honest book; every figure carries its proof | **Chosen.** It joins both halves of the name to the product's core rule |
| Steady ground | Calm, steady footing in money matters | Kept as tone, not the idea: too generic on its own |
| The household ledger | Modern *bahi-khata* for the family | Kept as heritage: useful in India-facing stories, but "ledger" sounds like work |

The chosen idea drives the symbol (a roofline holding a check mark), the promise and the voice.

## 2. Voice and tone

**Traits.**

| We are… | not… | In practice |
|---|---|---|
| **Honest** | evasive | "We don't know this yet: 2 statements are missing." Never a silent zero |
| **Plain-spoken** | jargon-heavy | "Money you owe", not "liabilities", with the accounting term one click away |
| **Calm** | alarmist | No red for ordinary spending; urgency only when something is actually due or wrong |
| **Respectful** | preachy | We explain trade-offs; we don't lecture about lattes |
| **Precise** | vague | "₹1,23,450.00 as of 30 Nov 2026", not "about 1.2 lakh" |

**How tone shifts.**

| Moment | Tone | Example |
|---|---|---|
| Onboarding | Warm, encouraging, short | "Let's add your first account. You can always fix it later; nothing is lost." |
| Everyday use | Quiet, factual | "Recorded. Groceries ₹450.00 from HDFC Savings." |
| Success | Brief, specific, no confetti | "October is reconciled. All 8 accounts match their statements." |
| Warning | Clear and actionable | "ICICI card bill of ₹12,000.00 is due in 3 days." |
| Error | Own it, say what to do | "This entry doesn't balance: debits are ₹100.00 more than credits. Adjust a line, or save it as a draft." |
| Empty state | Helpful next step | "No loans yet. Add one to see what you owe and when it ends." |
| Guidance | Labelled, with assumptions | "Estimate, assuming your salary arrives on the 1st. Not advice." |
| Marketing | Confident, never hype | "One true book for your household's money." |

**Microcopy library** (real screens from the specs):

| Screen (source) | Element | Copy |
|---|---|---|
| Dashboard (F07 US1) | Headline labels | "What you own", "What you owe", "Net worth", "Available now", "Saved this month" |
| Dashboard (F07 US2) | Unknowns panel | "Not counted yet" · "3 items have no value. They are not counted as ₹0." |
| Dashboard (F07 US3) | Freshness | "Up to date to 30 Nov" · "HDFC Savings: last statement 42 days ago" |
| Dashboard (F07 US8) | Projection | "In six months (estimate)" |
| Record (F01 US1) | Form title / button | "Record money in or out" · "Record" · "Save as draft" |
| Record (F01 US1) | Unbalanced error | "This entry is off by ₹100.00. Debits and credits must match before it can be recorded." |
| Entry detail (F01 US2) | Correction | "Correct this entry" · helper: "We'll reverse the original and record the right one. Both stay in the history." |
| Entry detail (F01) | Lines toggle | "Show journal lines" / "Hide journal lines" |
| Fact status (F01 FR-013) | Badges | "Verified", "Derived", "Inferred", "Unknown" · tooltip for Inferred: "Entered by you; not yet matched to a statement. Counted in full." |
| Import (F03 US2) | Failed verification | "This statement didn't add up, so nothing was posted. Review 2 lines to continue." |
| Triage (F04 US2) | Queue header | "12 to categorise" · shortcut hint: "Press 1–9 to pick a category" |
| Bills (F10 US1) | Overdue | "Overdue by 2 days" (icon + text, never colour alone) |
| Periods (F01 US9) | Unlock | "Unlocking October lets entries change. Confirm it's you and tell us why." |
| Assistant (F18 US2) | No data | "That isn't in your data. I can see statements up to 30 Nov; nothing for that account." |
| Assistant (F18 US3) | Declined action | "I can't change records. Here's where you can do it yourself: Record → Transfer." |
| Tenant page (F22 US10) | Payment proof | "Upload your payment screenshot. Your bill is marked paid only after the owner confirms it." |

**Writing rules.**
- Sentence case for everything.
- Numerals for numbers.
- Always show the currency: ₹1,23,450.00, with Indian grouping.
- Dates as "30 Nov 2026".
- Say "you" and "your household". Never say "users".

## 3. Logo direction

**Concept.** A wordmark set in Source Serif 4 Semibold, next to a symbol: a homestead roofline
in teal, whose interior holds a check mark in hearth amber. It reads as "the proven home" at a
glance. Draft: [`assets/truestead-wordmark.svg`](assets/truestead-wordmark.svg).

| Rule | Value |
|---|---|
| Clear space | The height of the symbol's roof (≈ 15/48 of the logo height) on all sides |
| Minimum size | Lockup 120 px wide on screen; symbol alone 16 px (favicon) |
| Colours on light | Roof `teal.700` #12564F · check `amber.700` #91470E · text `stone.900` #24221F |
| Colours on dark | Roof `teal.300` #6FC0B5 · check `amber.300` #F5B952 · text `stone.50` #F7F6F3 |
| One-colour | All parts in `stone.900` (light) or `stone.50` (dark) |

**Misuse:**
- Don't stretch, rotate or outline the logo.
- Don't recolour it outside the four variants above.
- Don't put it on photos or busy backgrounds.
- Don't add effects (shadows, gradients, glow).
- Don't swap the typeface.
- Don't put text inside the roof.

**Before production:** convert the text to outlines, hint the symbol at 16, 24 and 32 px, and
test it as a maskable PWA icon.

## 4. Colour

**Rationale for usability.**
- **Deep teal** (primary) reads as steady and trustworthy without bank-blue sameness. It also keeps
  **green** free for success and money in, and **red** free for errors and overdue items.
- **Warm stone** neutrals feel like paper and are easy on the eyes for long reconciliation
  sessions.
- **Hearth amber** is a small accent, used only for highlights and the logo check.
- See the [research report §8](../research/ai-ui-research.md#8-recommendations-on-colour-and-design-for-usability).

**Key colours.**

| Role | Token | HEX | RGB | HSL |
|---|---|---|---|---|
| Brand teal (primary action, light) | `primitive.color.teal.700` | `#12564F` | rgb(18, 86, 79) | hsl(174, 65%, 20%) |
| Brand teal (primary action, dark) | `primitive.color.teal.300` | `#6FC0B5` | rgb(111, 192, 181) | hsl(172, 39%, 59%) |
| Teal 600 (focus ring, light) | `primitive.color.teal.600` | `#156A60` | rgb(21, 106, 96) | hsl(173, 67%, 25%) |
| Hearth amber (accent text, light) | `primitive.color.amber.700` | `#91470E` | rgb(145, 71, 14) | hsl(26, 82%, 31%) |
| Hearth amber (accent, dark) | `primitive.color.amber.300` | `#F5B952` | rgb(245, 185, 82) | hsl(38, 89%, 64%) |
| Stone 50 (canvas, light) | `primitive.color.stone.50` | `#F7F6F3` | rgb(247, 246, 243) | hsl(45, 20%, 96%) |
| White (surface, light) | `primitive.color.stone.0` | `#FFFFFF` | rgb(255, 255, 255) | hsl(0, 0%, 100%) |
| Stone 900 (text, light / surface, dark) | `primitive.color.stone.900` | `#24221F` | rgb(36, 34, 31) | hsl(36, 7%, 13%) |
| Stone 950 (canvas, dark) | `primitive.color.stone.950` | `#171614` | rgb(23, 22, 20) | hsl(40, 7%, 8%) |
| Stone 600 (secondary text, light) | `primitive.color.stone.600` | `#5C5850` | rgb(92, 88, 80) | hsl(40, 7%, 34%) |
| Stone 500 (muted text, input border, light) | `primitive.color.stone.500` | `#736E63` | rgb(115, 110, 99) | hsl(41, 7%, 42%) |
| Green 700 (success, money in, light) | `primitive.color.green.700` | `#145F36` | rgb(20, 95, 54) | hsl(147, 65%, 23%) |
| Red 600 (danger action, light) | `primitive.color.red.600` | `#B9352A` | rgb(185, 53, 42) | hsl(5, 63%, 45%) |
| Red 700 (danger text, light) | `primitive.color.red.700` | `#992C24` | rgb(153, 44, 36) | hsl(4, 62%, 37%) |
| Amber 800 (warning text, light) | `primitive.color.amber.800` | `#753911` | rgb(117, 57, 17) | hsl(24, 75%, 26%) |
| Blue 700 (info text, light) | `primitive.color.blue.700` | `#22459E` | rgb(34, 69, 158) | hsl(223, 65%, 38%) |

**Full ramps** (HEX; RGB and HSL derive from these):

| Step | teal | amber | stone | green | red | blue |
|---|---|---|---|---|---|---|
| 0 | — | — | `#FFFFFF` | — | — | — |
| 50 | `#EDF7F5` | `#FFF7EB` | `#F7F6F3` | `#EEFAF2` | `#FEF3F2` | `#EFF5FF` |
| 100 | `#D2EDE8` | `#FDEACB` | `#EFEDE8` | `#D3F2DE` | `#FDE2DF` | `#DCE8FD` |
| 200 | `#A6DAD2` | `#FAD48F` | `#E2DFD8` | `#A6E3BC` | `#FBC6C0` | `#BDD4FB` |
| 300 | `#6FC0B5` | `#F5B952` | `#CCC8BE` | `#6FCB93` | `#F59C93` | `#8FB6F7` |
| 400 | `#3DA295` | `#EE9C2A` | `#A6A094` | `#3DAE6B` | `#EB6B5F` | `#5D92F0` |
| 500 | `#1E8477` | `#D97E12` | `#736E63` | `#1F9152` | `#D94636` | `#3A70E0` |
| 600 | `#156A60` | `#B6600C` | `#5C5850` | `#167641` | `#B9352A` | `#2856C4` |
| 700 | `#12564F` | `#91470E` | `#47443E` | `#145F36` | `#992C24` | `#22459E` |
| 800 | `#114641` | `#753911` | `#33312C` | `#134C2D` | `#7E2722` | `#213C80` |
| 900 | `#0E3935` | `#612F12` | `#24221F` | `#113E26` | `#682420` | `#1F3567` |
| 950 | `#07211F` | `#381705` | `#171614` | `#072314` | `#3A0F0C` | `#141F3D` |

**Semantic meaning.**

| Meaning | Colour | Always paired with |
|---|---|---|
| Success · Verified fact | Green | Check icon + word |
| Info · Derived fact | Blue | Calculator icon + word |
| Warning · Inferred fact | Amber | Pencil or alert icon + word |
| Danger · error · overdue | Red | Alert icon + word |
| Unknown | Stone, dashed border | Question icon + "Unknown" |
| Money in | Green | "+" sign |
| Money out | Body text colour | "−" sign (never red) |

**Chart colours** (fixed order; validated for colour-blind separation and ≥ 3:1 against the surface):

| Slot | Light | Dark | Used for |
|---|---|---|---|
| 1 | `#00897B` teal | `#1BA391` | First series |
| 2 | `#D97E12` amber | `#D07A16` | Second series |
| 3 | `#3A70E0` blue | `#5D92F0` | Third series |
| 4 | `#D55181` rose | `#D55181` | Fourth series (stacked or adjacent forms only) |
| 5 | `#6250D6` violet | `#9085E9` | Fifth series (stacked or adjacent forms only) |

Scatter-type charts, where every pair must be distinguishable, use at most 3 series; the rest fold
into "Other". Every chart with two or more series has a legend, direct labels and a table view.

**Calculated WCAG contrast** for every recommended text/background and non-text pair (generated from
the tokens; AA needs 4.5:1 for text, 3:1 for UI boundaries and graphics):

| Pair (semantic tokens) | Needs | Light colours | Light ratio | Dark colours | Dark ratio |
|---|---|---|---|---|---|
| `text.primary` on `bg.canvas` | 4.5:1 | #24221F on #F7F6F3 | **14.68** ✅ | #F7F6F3 on #171614 | **16.73** ✅ |
| `text.primary` on `bg.surface` | 4.5:1 | #24221F on #FFFFFF | **15.87** ✅ | #F7F6F3 on #24221F | **14.68** ✅ |
| `text.primary` on `bg.surface-raised` | 4.5:1 | #24221F on #FFFFFF | **15.87** ✅ | #F7F6F3 on #33312C | **12.02** ✅ |
| `text.secondary` on `bg.canvas` | 4.5:1 | #5C5850 on #F7F6F3 | **6.55** ✅ | #CCC8BE on #171614 | **10.83** ✅ |
| `text.secondary` on `bg.surface` | 4.5:1 | #5C5850 on #FFFFFF | **7.08** ✅ | #CCC8BE on #24221F | **9.50** ✅ |
| `text.secondary` on `bg.surface-sunken` | 4.5:1 | #5C5850 on #EFEDE8 | **6.05** ✅ | #CCC8BE on #171614 | **10.83** ✅ |
| `text.muted` on `bg.canvas` | 4.5:1 | #736E63 on #F7F6F3 | **4.69** ✅ | #A6A094 on #171614 | **6.96** ✅ |
| `text.muted` on `bg.surface` | 4.5:1 | #736E63 on #FFFFFF | **5.07** ✅ | #A6A094 on #24221F | **6.10** ✅ |
| `text.link` on `bg.canvas` | 4.5:1 | #12564F on #F7F6F3 | **7.87** ✅ | #6FC0B5 on #171614 | **8.51** ✅ |
| `text.link` on `bg.surface` | 4.5:1 | #12564F on #FFFFFF | **8.50** ✅ | #6FC0B5 on #24221F | **7.47** ✅ |
| `text.link` on `bg.selected` | 4.5:1 | #12564F on #EDF7F5 | **7.78** ✅ | #6FC0B5 on #07211F | **7.93** ✅ |
| `text.accent` on `bg.surface` | 4.5:1 | #91470E on #FFFFFF | **6.75** ✅ | #F5B952 on #24221F | **9.02** ✅ |
| `text.on-primary` on `action.primary` | 4.5:1 | #FFFFFF on #12564F | **8.50** ✅ | #07211F on #6FC0B5 | **7.93** ✅ |
| `text.on-primary` on `action.primary-hover` | 4.5:1 | #FFFFFF on #114641 | **10.63** ✅ | #07211F on #A6DAD2 | **10.90** ✅ |
| `text.primary` on `action.secondary` | 4.5:1 | #24221F on #FFFFFF | **15.87** ✅ | #F7F6F3 on #33312C | **12.02** ✅ |
| `text.on-danger` on `action.danger` | 4.5:1 | #FFFFFF on #B9352A | **5.82** ✅ | #3A0F0C on #F59C93 | **8.02** ✅ |
| `text.inverse` on `bg.inverse` | 4.5:1 | #F7F6F3 on #24221F | **14.68** ✅ | #24221F on #EFEDE8 | **13.56** ✅ |
| `money.inflow` on `bg.surface` | 4.5:1 | #145F36 on #FFFFFF | **7.72** ✅ | #6FCB93 on #24221F | **8.04** ✅ |
| `money.outflow` on `bg.surface` | 4.5:1 | #24221F on #FFFFFF | **15.87** ✅ | #F7F6F3 on #24221F | **14.68** ✅ |
| `money.unknown` on `bg.surface` | 4.5:1 | #736E63 on #FFFFFF | **5.07** ✅ | #A6A094 on #24221F | **6.10** ✅ |
| `status.success.fg` on `status.success.bg` | 4.5:1 | #145F36 on #EEFAF2 | **7.20** ✅ | #A6E3BC on #072314 | **11.38** ✅ |
| `status.warning.fg` on `status.warning.bg` | 4.5:1 | #753911 on #FFF7EB | **8.41** ✅ | #FAD48F on #381705 | **11.51** ✅ |
| `status.danger.fg` on `status.danger.bg` | 4.5:1 | #992C24 on #FEF3F2 | **7.05** ✅ | #FBC6C0 on #3A0F0C | **11.12** ✅ |
| `status.info.fg` on `status.info.bg` | 4.5:1 | #22459E on #EFF5FF | **7.95** ✅ | #BDD4FB on #141F3D | **10.81** ✅ |
| `fact.verified.fg` on `fact.verified.bg` | 4.5:1 | #145F36 on #EEFAF2 | **7.20** ✅ | #A6E3BC on #072314 | **11.38** ✅ |
| `fact.derived.fg` on `fact.derived.bg` | 4.5:1 | #22459E on #EFF5FF | **7.95** ✅ | #BDD4FB on #141F3D | **10.81** ✅ |
| `fact.inferred.fg` on `fact.inferred.bg` | 4.5:1 | #753911 on #FFF7EB | **8.41** ✅ | #FAD48F on #381705 | **11.51** ✅ |
| `fact.unknown.fg` on `fact.unknown.bg` | 4.5:1 | #5C5850 on #EFEDE8 | **6.05** ✅ | #CCC8BE on #33312C | **7.78** ✅ |
| `border.input` on `bg.surface` | 3.0:1 | #736E63 on #FFFFFF | **5.07** ✅ | #A6A094 on #24221F | **6.10** ✅ |
| `border.input` on `bg.canvas` | 3.0:1 | #736E63 on #F7F6F3 | **4.69** ✅ | #A6A094 on #171614 | **6.96** ✅ |
| `border.focus` on `bg.surface` | 3.0:1 | #156A60 on #FFFFFF | **6.44** ✅ | #6FC0B5 on #24221F | **7.47** ✅ |
| `border.focus` on `bg.canvas` | 3.0:1 | #156A60 on #F7F6F3 | **5.96** ✅ | #6FC0B5 on #171614 | **8.51** ✅ |
| `status.success.icon` on `bg.surface` | 3.0:1 | #167641 on #FFFFFF | **5.67** ✅ | #6FCB93 on #24221F | **8.04** ✅ |
| `status.warning.icon` on `bg.surface` | 3.0:1 | #B6600C on #FFFFFF | **4.50** ✅ | #F5B952 on #24221F | **9.02** ✅ |
| `status.danger.icon` on `bg.surface` | 3.0:1 | #B9352A on #FFFFFF | **5.82** ✅ | #F59C93 on #24221F | **7.60** ✅ |
| `status.info.icon` on `bg.surface` | 3.0:1 | #2856C4 on #FFFFFF | **6.52** ✅ | #8FB6F7 on #24221F | **7.71** ✅ |
| `data.series-1` on `bg.surface` | 3.0:1 | #00897B on #FFFFFF | **4.32** ✅ | #1BA391 on #24221F | **5.06** ✅ |
| `data.series-2` on `bg.surface` | 3.0:1 | #D97E12 on #FFFFFF | **3.02** ✅ | #D07A16 on #24221F | **4.89** ✅ |
| `data.series-3` on `bg.surface` | 3.0:1 | #3A70E0 on #FFFFFF | **4.59** ✅ | #5D92F0 on #24221F | **5.16** ✅ |
| `data.series-4` on `bg.surface` | 3.0:1 | #D55181 on #FFFFFF | **3.94** ✅ | #D55181 on #24221F | **4.02** ✅ |
| `data.series-5` on `bg.surface` | 3.0:1 | #6250D6 on #FFFFFF | **5.77** ✅ | #9085E9 on #24221F | **5.08** ✅ |
| `data.axis` on `bg.surface` | 4.5:1 | #736E63 on #FFFFFF | **5.07** ✅ | #A6A094 on #24221F | **6.10** ✅ |

## 5. Typography

| Role | Typeface | Why |
|---|---|---|
| Interface and numbers | **IBM Plex Sans** (OFL) | Figures are fixed-width by default, so money columns line up; includes ₹ (browser-verified 2026-12-01); has Devanagari and Arabic companions for Hindi and Urdu later |
| Headings and display | **Source Serif 4** (OFL) | Warm, bookish serif for the "household ledger" feel; used only for page titles, hero figures labels and marketing |
| References and code | **IBM Plex Mono** (OFL) | Reference numbers, journal line codes |
| Fallbacks | Plex Sans Devanagari → Noto Sans Gurmukhi → system-ui | Covers the languages in F09 (Hindi, Punjabi; Urdu and Pashto via Plex Sans Arabic when the UI is localised) |

**Type scale** (base 16 px, ratio ≈ 1.2 minor third, rounded to the 4 px grid):

| Token | Size | Line height | Weight | Use |
|---|---|---|---|---|
| `display` | 36 px / 2.25 rem | 1.2 | 600 serif | Marketing, empty hero |
| `heading-1` | 30 px / 1.875 rem | 1.2 | 600 serif | Page title |
| `heading-2` | 24 px / 1.5 rem | 1.333 | 600 sans | Section |
| `heading-3` | 20 px / 1.25 rem | 1.333 | 600 sans | Card title |
| `body-lg` | 18 px / 1.125 rem | 1.5 | 400 | Intro text |
| `body` | 16 px / 1 rem | 1.5 | 400 | Default |
| `body-sm` | 14 px / 0.875 rem | 1.5 | 400 | Table cells, help text |
| `label` | 14 px / 0.875 rem | 1.5 | 500 | Form labels, buttons |
| `caption` | 12 px / 0.75 rem | 1.333 | 400 | Timestamps, footnotes (never essential info) |
| `figure-hero` | 36 px / 2.25 rem | 1.2 | 600 sans | Headline money figures |
| `figure` | 16 px / 1 rem | 1.5 | 500 sans | Money in tables |

**Rules.**
- Money is always IBM Plex Sans, right-aligned in tables, with the ₹ sign and two decimals in
  detail views. Summary tiles may show "₹1.23 Cr" with the exact figure in a tooltip and the
  drill-down.
- Indian grouping (1,23,45,678.00) everywhere.
  [ASSUMPTION — extended from `specs/011-financial-reports/spec.md`, which requires it for reports]
- No text below 12 px. Body text is never lighter than `text.secondary`.
- Line length is capped at 72 characters (`size.reading-max`) for prose.

## 6. Iconography and imagery

- **Icons:** [Lucide](https://lucide.dev) (ISC licence; shadcn/ui's default set).
  - **Size and stroke:** 16 px inline with a 1.5 px stroke, 20 px in buttons and navigation with
    a 1.75 px stroke, 24 px standalone with a 2 px stroke.
  - **Rounding:** rounded caps and joins, matching the logo.
  - **Never alone:** icons always come with a text label, or with an accessible name when used in
    an IconButton.
- **Fact-status icons:**
  - Verified = `badge-check`
  - Derived = `calculator`
  - Inferred = `pencil-line`
  - Unknown = `circle-help`
- **Illustration:** simple line drawings in `stone.600`, with one teal or amber accent: houses,
  ledgers, documents. Used only in empty states and onboarding.
- **Photography:** none in the product. Marketing uses real (anonymised) product screenshots, not
  stock photos of smiling families.
- **Screenshots and demos** use the anonymised seed household; never real data.

## 7. Motion

| Token | Duration | Use |
|---|---|---|
| `motion.duration.fast` | 100 ms | Hover, press, toggle |
| `motion.duration.base` | 150 ms | Dropdowns, tooltips, tabs |
| `motion.duration.moderate` | 200 ms | Dialogs and drawers in |
| `motion.duration.slow` | 300 ms | Page-level transitions, chart reveal |

**Easing curves.**

| Token | Curve | Use |
|---|---|---|
| `motion.easing.standard` | `cubic-bezier(0.2, 0, 0, 1)` | Most movement |
| `motion.easing.enter` | `cubic-bezier(0, 0, 0, 1)` | Elements coming in |
| `motion.easing.exit` | `cubic-bezier(0.3, 0, 1, 1)` | Elements leaving |

**Rules.**
- Animate only to explain a change: something opened, moved, or was added.
- Never animate money figures counting up. They must be readable immediately.
- No looping animations. Skeletons pulse at most once every 1.5 s.
- **Reduced motion:** under `prefers-reduced-motion: reduce`, every duration token becomes 0 ms
  (built into `theme.css`). Fades replace slides where some feedback is still needed.

## 8. Attribution

- **Product brand first.** The product is "Truestead"; the maker credit is secondary.
- **Footer** (app and site), in `caption` style and `text.muted`: "Truestead by Diljot Singh ·
  Open source (MIT)".
- **About page:** "Truestead is built by Diljot Singh, an independent maker, in public." Link to the
  GitHub repository.
- **App metadata:**
  - `name`: "Truestead"
  - `description`: "One true book for your household's money."
  - `author`: "Diljot Singh"
- **Never** invent a company name or legal entity. No "Inc.", "Pvt. Ltd." or "Labs".
