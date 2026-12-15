# Design system

The existing system (`design-system/`, DESIGN_RULES.md) is kept. The prototype copies its token values for light
and dark, IBM Plex Sans and Source Serif 4 (embedded, OFL), 4 px spacing, 6/8/12 px radii and 40/32 px controls.
One deviation: muted text is `#6B665C` rather than `#736E63`, for contrast on sunken surfaces.

| Addition to propose | Why | States |
|---|---|---|
| Bottom navigation | UX-002; patterns.md already specifies it | default, current, focus, badge |
| Section tabs as links | UX-003, 004 | default, hover, current, focus |
| Review queue (list and detail) | UX-005 | selected, bulk, empty, locked, disabled |
| Command palette | finding things | open, results, no match |
| Stacked table rows | UX-007 | with selection, long text |
| Undo toast | recovery | with and without undo; never the only copy |

patterns.md asks for a collapsed sidebar at 768 to 1023 px; the prototype uses the bottom bar there instead.
