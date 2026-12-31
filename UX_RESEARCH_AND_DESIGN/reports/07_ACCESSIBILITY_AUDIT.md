# Accessibility audit of the existing app (target WCAG 2.2 AA)

**Automated:** axe on 36 routes, light theme, 1280 px: one violation (`color-contrast`, /review).

| Manual or scripted finding | Criterion | Note |
|---|---|---|
| No navigation below 1024 px | 2.4.5 Multiple Ways (at risk) | UX-002 |
| No current-location marker | 2.4.8 Location (AAA, advisory) | UX-003 |
| Page-level sideways scroll on two routes | 1.4.10 Reflow (data tables excepted, page chrome not) | UX-007 |
| 51 Tab presses to reach content on /transactions | 2.4.1 met by the skip link | friction only |

**Good:** skip link, spoken money text, labelled fields, visible focus token, reduced-motion tokens.
**Not tested:** screen readers, zoom, dark theme, compact density, forced colours. No compliance claim is made.
Prototype results: `../testing/ACCESSIBILITY_RESULTS.md`.
