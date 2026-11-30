# Truestead accessibility checklist (WCAG 2.2 AA)

Every screen must pass this list before it ships. "How to check" says how to verify it, by hand or
with a tool. The contrast numbers come from the tokens; see the
[brand guidelines](../docs/brand/brand-guidelines.md#4-colour).

## Colour and contrast

| ✓ | Requirement | WCAG | How Truestead meets it | How to check |
|---|---|---|---|---|
| ☐ | Text contrast ≥ 4.5:1 (≥ 3:1 for text ≥ 24 px, or ≥ 18.66 px bold) | 1.4.3 | All `text.*` tokens on `bg.*` tokens pass in light and dark. The lowest is `text.muted` on `bg.canvas` at 4.69:1 | Use tokens only; spot-check with the browser contrast picker |
| ☐ | UI boundaries and graphics ≥ 3:1 | 1.4.11 | `border.input` 5.07:1 (light) and 6.10:1 (dark) on the surface; focus ring 6.44 / 7.47; status icons and chart series ≥ 3:1 | Inspect input borders, focus rings, chart marks and icons |
| ☐ | Colour is never the only cue | 1.4.1 | Fact status = icon + word. Money = sign + colour. Overdue = icon + text. Charts = legend + direct labels + table view | View the screen in greyscale: is everything still understandable? |
| ☐ | Dark mode passes the same checks | 1.4.3, 1.4.11 | The dark values are separately validated in the token contrast table | Toggle `data-theme="dark"` and repeat |

## Focus and keyboard

| ✓ | Requirement | WCAG | How | Check |
|---|---|---|---|---|
| ☐ | Everything works with a keyboard alone | 2.1.1 | Radix primitives; no click-only `div`s | Unplug the mouse; complete the task |
| ☐ | No keyboard traps (except modal dialogs, which close with Esc) | 2.1.2 | Dialog and Drawer patterns | Tab through every overlay |
| ☐ | A logical focus order | 2.4.3 | DOM order = visual order; no positive `tabindex` | Tab through the page |
| ☐ | Focus always visible | 2.4.7 | 2 px `border.focus` ring via `:focus-visible` | Tab through the page in both themes |
| ☐ | Focused item not hidden by sticky bars | 2.4.11 (new in 2.2) | `scroll-padding` equal to the topbar and bottom-bar heights | Tab to items near the sticky bars |
| ☐ | A skip link to the main content | 2.4.1 | The first focusable element; target `<main id="content" tabindex="-1">` | Press Tab once, then Enter |
| ☐ | Keyboard paths for core tasks | 2.1.1 | Triage shortcuts (J/K, 1–9, Enter) are documented and can be turned off | Follow the paths below |
| ☐ | Single-key shortcuts can be turned off or remapped | 2.1.4 | Setting: "Keyboard shortcuts on/off" | Toggle and test |

**Keyboard paths to test on every release:**
1. Record an expense: Topbar "Record" → amount → date → account → category → Record.
2. Correct an entry: Entry → "Correct this entry" → reason → Confirm, then focus returns.
3. Triage 5 items with the keyboard only.
4. Open the assistant, ask a question, and follow a citation.
5. Lock and unlock a month, including re-authentication.

## Targets and input

| ✓ | Requirement | WCAG | How | Check |
|---|---|---|---|---|
| ☐ | Targets ≥ 24 × 24 px, or enough spacing | 2.5.8 (new in 2.2) | Controls are 32–40 px; 44 px on touch | Measure the smallest icon buttons |
| ☐ | No dragging-only interactions | 2.5.7 (new in 2.2) | Reordering and chart ranges also have buttons or inputs | Try each drag feature without dragging |
| ☐ | Labels match accessible names | 2.5.3 | Visible label text starts the accessible name | Voice control: say the label |
| ☐ | Inputs have labels and instructions | 3.3.2 | Visible labels; hints linked with `aria-describedby` | Screen reader on each form |
| ☐ | Errors identified and described with suggestions | 3.3.1, 3.3.3 | See validation in [patterns.md](patterns.md#form-validation) | Submit invalid data |
| ☐ | Financial submissions can be reversed or confirmed | 3.3.4 | Corrections by reversal; confirmation dialogs for deletes and unlocks | Review each destructive flow |
| ☐ | Don't ask for the same information twice | 3.3.7 (new in 2.2) | Defaults to the last-used account; prefilled re-entry | Repeat a multi-step flow |
| ☐ | Sign-in has no cognitive test | 3.3.8 (new in 2.2) | Passkeys; TOTP fields allow paste; password managers work | Sign in with a password manager and with paste |
| ☐ | Consistent help | 3.2.6 (new in 2.2) | Help link in the same place (user menu) on every page | Compare pages |

## Structure, names and announcements

| ✓ | Requirement | WCAG | How | Check |
|---|---|---|---|---|
| ☐ | Page title per screen | 2.4.2 | "Dashboard · Truestead" | Check the tab titles |
| ☐ | Landmarks and headings | 1.3.1 | `header`, `nav`, `main`, one `h1`, headings in order | Screen-reader headings list |
| ☐ | Tables use real table markup | 1.3.1 | `<th scope>`, caption | Screen reader: navigate the table |
| ☐ | Icon-only controls have names | 4.1.2 | `aria-label` + Tooltip | Accessibility tree |
| ☐ | Status messages announced without moving focus | 4.1.3 | Toasts `role="status"`; errors `role="alert"`; the assistant answer in a polite live region | Screen reader while recording |
| ☐ | Money read correctly | 1.3.1 | "minus 450 rupees", not "dash 450" | Screen reader on money cells |
| ☐ | Language set | 3.1.1 | `<html lang="en-IN">`; `lang` on any Hindi, Punjabi or Urdu text | Inspect |

## Content, motion and layout

| ✓ | Requirement | WCAG | How | Check |
|---|---|---|---|---|
| ☐ | Reflow at 320 px, no loss at 200% zoom | 1.4.10, 1.4.4 | Mobile-first layout | Zoom to 400% on desktop |
| ☐ | Text spacing can be increased | 1.4.12 | No fixed-height text containers | Apply a text-spacing bookmarklet |
| ☐ | Hover and focus content can be dismissed and hovered | 1.4.13 | Tooltip rules | Hover, then press Esc |
| ☐ | Reduced motion respected | 2.3.3 (AAA, adopted) | Duration tokens become 0 ms; no auto-playing motion | OS reduced-motion setting on |
| ☐ | Nothing flashes more than 3 times per second | 2.3.1 | No flashing content | Review |
| ☐ | Enough time | 2.2.1 | No form time-outs; toasts with actions stay until dismissed | Leave a form open for 20 minutes |
| ☐ | Charts have a table alternative | 1.1.1 | A "View as table" toggle on every chart | Screen reader on a chart |

## Testing routine

1. **Automated:** axe-core in Playwright on every page, in both themes and both densities. Must
   have zero violations.
2. **Manual keyboard pass:** the five keyboard paths above.
3. **Screen reader:** NVDA + Firefox on Windows, and VoiceOver + Safari on iOS, for the dashboard,
   record, triage and assistant screens.
4. **Usability:** 5 participants per major release, at least one using a screen reader or
   magnification. This complements F01 SC-004.
