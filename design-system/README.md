# Truestead design system

Tokens, component guidance and the rules every screen follows.

| What | Where |
|---|---|
| Rules for people and agents | [`DESIGN_RULES.md`](../DESIGN_RULES.md) |
| Token source of truth (DTCG 2025.10) | [`tokens/tokens.json`](tokens/tokens.json) |
| Generated, never edited by hand | `tokens/theme.css`, `tokens/tailwind.css`, `tokens/figma-variables.json`, [`docs/brand/contrast-table.md`](../docs/brand/contrast-table.md) |
| Components, patterns, accessibility | [`components.md`](components.md), [`patterns.md`](patterns.md), [`accessibility.md`](accessibility.md) |
| Live gallery (dev only) | `/design-system` in the frontend, every component in light, dark, comfortable and compact |

## Changing a token

1. Edit the values in [`tools/build_tokens.py`](tools/build_tokens.py) (it holds the token tree).
2. Run `python design-system/tools/build_tokens.py` from the repository root. It refuses to write if
   an alias is missing, a semantic colour holds a raw value, a component token skips the semantic
   layer, or a listed text/background pair falls below its WCAG ratio in either theme.
3. Commit the regenerated files. CI runs `build_tokens.py --check` and the generator tests
   (`pytest design-system/tools`) and fails when the committed files are stale.

## Importing the variables into Figma

`tokens/figma-variables.json` maps the tokens onto two Figma variable collections:
**Truestead / Primitives** (one mode, `Value`) and **Truestead / Semantic** (modes `Light` and `Dark`,
aliasing the primitives; each variable carries its CSS name in `codeSyntax.WEB`).

1. In Figma open **Local variables**, then use a DTCG- or JSON-aware import plugin (or the Variables
   REST API) and choose `figma-variables.json`.
2. Check that the Semantic collection has the `Light` and `Dark` modes and that, for example,
   `bg/canvas` resolves to `stone/50` in light and `stone/950` in dark.
3. Round trip: change one primitive in `tools/build_tokens.py`, regenerate, re-import, and confirm the
   semantic variables that alias it follow. Record the date and result below.

| Round trip verified | By | Result |
|---|---|---|
| Not yet done (needs a Figma file and a designer) | | |
