# Prototype accessibility results

**Automated:** axe (WCAG 2.0 to 2.2 A and AA), 43 main screens in light and dark, and every page listed in search in light: no violations.
**Scripted keyboard:** command palette, categorise keys, dialog focus in, Escape, focus return, error summary.
**Layout:** no page-level sideways scroll at 320, 375, 390, 430, 768, 1024, 1280, 1440 and 1920 px; no control
under 24x24 px at 375 px.
**Not tested:** screen readers, touch devices, browser zoom and text spacing, Firefox, Safari, forced colours.
**Open issue:** the single-key shortcuts (J, K, Z, 1 to 6) cannot be turned off or remapped. Check against WCAG
2.1.4 before building.
