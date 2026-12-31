# Research evidence

Fetched 14 Dec 2026. Category B standards, C applied research, D convention. References in `19`.

| ID | Recommendation | Source | Cat | Method and limits | Confidence | Validate by |
|---|---|---|---|---|---|---|
| R1 | Visible labelled left navigation on desktop; less used items lower | NN/g 2021 | C | cites eyetracking; no study of item counts | Medium | first-click test |
| R2 | Always show where the user is | NN/g heuristic 1; WCAG 2.4.8 (AAA, advisory here) | B | | High | review |
| R3 | Important options first, rest on request, at most two levels | NN/g 2006 | C | old; cites a 46-application study | Medium | tree test |
| R4 | Small screens: lock headers or restructure; let people filter | NN/g 2017 | C | example-based | Medium | phone task |
| R5 | Reflow at 320 px; data tables may scroll in their own box | W3C 1.4.10 | B | | High | width sweep |
| R6 | Targets at least 24x24 px or spaced | W3C 2.5.8 | B | | High | size check |
| R7 | Sticky bars must not hide focus | W3C 2.4.11 | B | | High | keyboard walk |
| R8 | Predictable sorting, pagination and batch actions | Carbon data table | D | guidance, not evidence | Medium | usability test |
| R9 | Say where a suggestion came from; act alone only when sure | Xero page | D | vendor marketing | Low | usability test |
| R10 | Rules built from repeated choices, previewable | Actual Budget docs | D | documentation | Medium | usability test |

**Contrary evidence considered.** Grouping (R3) can reduce discoverability and NN/g says vertical menus can hold
many items (R1). The redesign groups and adds search; it does not remove pages.
**Not verified:** GOV.UK error-summary pages (did not resolve), Firefly III docs and an ACM CHI 2016 paper on
tracking abandonment (refused), Monarch help (refused), Material 3 navigation bar (title only). No claim rests
on them. `design-system/patterns.md` cites Baymard (2024) for blur-time validation; not re-checked.
