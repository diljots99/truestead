# Designing Truestead's UI with AI: research report

**Date:** 2026-12-01 · **Scope:** how to design and build Truestead's interface with AI agents, which
tools fit its stack, how to keep AI output on-brand and accessible, and what to learn from products
in its category · **Method:** desk research. Every source below is dated and tiered (see the
[source list](#sources)). Statements marked **[ANALYSIS]** are our reasoning, not a source's
finding. Statements marked **[ASSUMPTION — from file]** come from this repository.

## Executive summary

1. **Put the design system in the spec, not after it.** GitHub's Spec Kit launch post treats design
   constraints as part of the technical plan, and Figma's MCP guidance says AI output is only as
   consistent as the design-system context it is given. Truestead should ship tokens, components and
   a rules file *before* the first screen. [S1, S8]
2. **Unguided AI UI is generic and shallow.** NN/g found AI prototyping tools follow instructions but
   cannot weigh design trade-offs; Anthropic found models drift to the same "safe" fonts, colours and
   layouts unless steered. Detailed prompts plus a rules file are required. [S4, S16]
3. **Accessibility is the biggest risk in AI-built UI.** The pattern is missing labels, broken focus
   and keyboard traps that only show up during interaction, so code review alone misses them. Test
   with the keyboard and a screen reader, not only with automated tools. [S4; S20 considered, not relied on]
4. **WCAG 2.2 AA is the right target.** WCAG 2.2 is current (also ISO/IEC 40500:2025); WCAG 3 is
   still a working draft and does not replace it. [S2, S3]
5. **Colour must never carry meaning alone.** This matters doubly for finance, where gains, losses,
   overdue items and fact status are all tempting to colour-code. Pair every colour with a sign,
   label or icon. [S3]
6. **Dark mode: follow the operating system, offer an override, and design it deliberately.**
   Users expect the OS setting to apply; common failures are invisible graphics and low-contrast
   text, so dark mode needs its own validated colours. [S5]
7. **Use the standard token format.** The DTCG format reached its first stable version on
   2025-10-28; Truestead's tokens use it so Figma, Tailwind and agents can share one source. [S7]
8. **Best-fit stack for Truestead:** shadcn/ui + Radix + Tailwind v4 components (with AI Elements
   for the assistant), tokens in DTCG, Claude Code guided by `DESIGN_RULES.md`, Figma (optional)
   through its MCP server, and prompt-to-UI tools only for throwaway exploration. [S8–S14]
9. **Citations raise trust even when they are wrong.** For the AI assistant (F18), citations must be
   inline, next to the figure, and must open the real record. [S17]
10. **Where Truestead stands apart:** competitors sell automation and polish; Truestead sells
    *proof*. The UI should make fact status, unknowns and evidence visible everywhere, which no
    competitor reviewed does. [S21, S22, S24; ANALYSIS]

## 1. The professional workflow, mapped onto Spec Kit

| Spec Kit step | What happens to the UI | Tools | Evidence |
|---|---|---|---|
| Constitution | UI principle: tokens, components, WCAG 2.2 AA, `DESIGN_RULES.md` | Repo files | [S1] |
| Specify | User stories name the screens and states (empty, error, loading) | Spec Kit | [S1] |
| Clarify | Ask about audience, devices, density, languages | Spec Kit | [ASSUMPTION — from `.specify/templates/spec-template.md`] |
| Plan | Pick components; map each screen to a page template; list new components needed | Spec Kit plan, `design-system/patterns.md` | [S1] |
| (Explore) | Optional: generate 2–3 throwaway layouts to discuss | Stitch, v0, Figma Make | [S10, S11, S12] |
| Tasks | One task per component or screen, each citing tokens and the a11y checklist | Spec Kit tasks | [S1] |
| Implement | Agent builds from registry components and tokens only | Claude Code, shadcn MCP, Figma MCP | [S8, S9, S13] |
| Verify | Keyboard, screen reader, contrast, visual regression, 5-person usability test | Playwright, axe, manual | [S4; F01 SC-004] |

[ANALYSIS] The weak point in most AI workflows is between Plan and Implement: the agent is asked to
"build the dashboard" with no component inventory. Spec 022 (design system) closes that gap.

## 2. Tools by stage

| Stage | Tool | Strengths | Limits | Cost tier | Status / news |
|---|---|---|---|---|---|
| Prompt-to-UI | **Google Stitch** | Infinite canvas, voice, multi-screen flows, exports a `DESIGN.md` rules file | Beta; commentators doubt it for strict brand compliance and accessibility review | Free (Google Labs) | Major update 2026-03-19 [S10] |
| Prompt-to-UI | **v0 (Vercel)** | Generates Next.js + shadcn/ui; accepts a custom shadcn registry with your tokens | Trained on default shadcn; customisations can confuse it; registry guide marked "legacy", superseded by "Design Systems 2.0" | Free tier + paid | Docs updated 2026-11-27 [S11] |
| Prompt-to-UI | **Figma Make** | Inside Figma; can use imported libraries on paid plans | Users report uneven library support [S12 forum posts, 2025] | Paid seat | [S12] |
| Design-to-code | **Figma MCP server + Code Connect** | Feeds variables, components and layout to agents; can push rendered UI back to Figma | Figma's own benchmark (19.6% faster median task) is self-reported; messy systems get little benefit | Paid Dev seat | [S8, S9] |
| Components | **shadcn/ui CLI + MCP** | Open code, Radix accessibility primitives, registry spec, MCP for agents | You own the code: upgrades are manual | Free | CLI 3.0 + MCP, Aug 2025 [S13] |
| AI-native components | **AI Elements (Vercel)** | Conversation, message, prompt input, inline citation, sources; built on shadcn | Tied to the AI SDK; CSS-variables mode only | Free | Launched Aug 2025 [S14] |
| Agent | **Claude Code + frontend-design skill** | Works from repo rules; skill counters generic "AI look" | Without explicit rules it drifts to defaults | Subscription | [S16] |
| Tokens | **DTCG 2025.10** | One format for Figma, code and agents | Theming (modes) via the new Resolver module is still young | Free | Stable 2025-10-28 [S7] |
| Usability testing | Moderated sessions, 5 participants | Already required by F01 SC-004 | Manual effort | Free | [ASSUMPTION — from `specs/001-ledger-core/spec.md` SC-004] |

No shutdowns or acquisitions affecting these tools were found in the sources reviewed.

### Recommended stack for Truestead (Next.js 16 + Tailwind v4, planned in `specs/001-ledger-core/plan.md`)

| Stage | Tool | Why for Truestead | Cost | Risk |
|---|---|---|---|---|
| Rules | `DESIGN_RULES.md` + constitution principle + Spec Kit | Agent-agnostic, versioned with the code | Free | Rules ignored if not referenced from `CLAUDE.md` (done) |
| Tokens | `design-system/tokens/tokens.json` (DTCG) → `theme.css` + `tailwind.css` | One source for code, Figma and agents | Free | Generator must move into the repo (spec 022, T004) |
| Components | shadcn/ui + Radix, themed by the token CSS variables | Accessible primitives; same stack v0 and agents know best | Free | Customised components drift from upstream; pin versions |
| Assistant UI | AI Elements (conversation, inline citation, sources) | F18 needs streaming answers with inline citations | Free | Must restyle with tokens; review a11y of streaming regions |
| Build agent | Claude Code with `DESIGN_RULES.md` | Already the project's agent | Existing | Generic output if rules skipped |
| Exploration (optional) | Stitch or v0 for throwaway layouts | Fast divergence before committing | Free / low | Never ship generated code unreviewed |
| Figma (optional) | Figma + `figma-variables.json`; MCP server later | Only if a designer joins | Paid | Adds a second source of truth unless tokens stay canonical |
| Verify | Playwright + axe-core, keyboard and screen-reader pass, 5-user test | Catches interaction-only failures | Free | Automated tools miss many issues; manual pass is mandatory |

## 3. Keeping AI-generated UI on-brand

- **Tokens over values.** Give agents token names, never hex codes. Figma's MCP guidance and v0's
  registry docs both rely on structured design-system context rather than prose. [S8, S11]
- **A component registry, reused first.** Agents produce better, cheaper code when mapped to real
  components (Code Connect benchmark: fewer tokens, faster tasks; vendor-reported). [S9]
- **A rules file the agent always reads.** Stitch's `DESIGN.md`, Anthropic's skills and Figma's
  "design system rules" all converge on a markdown rules file. Truestead's is `DESIGN_RULES.md`. [S10, S16, S8]
- **A constitution-level principle,** so every plan's Constitution Check catches violations. [S1]
- **A pre-ship checklist** the agent runs before calling UI work done (in `DESIGN_RULES.md`).

## 4. Common failures of AI-generated UI and how to prevent them

| Failure | Prevention in Truestead | Source |
|---|---|---|
| Generic look: default fonts, purple gradients, cookie-cutter cards | Brand fonts and palette fixed in tokens; banned-pattern list | [S16] |
| Shallow component understanding (looks right, behaves wrong) | Use Radix/shadcn primitives; every component has all states specified | [S4] |
| Unlabelled controls, broken focus, keyboard traps | Accessibility checklist; keyboard + screen-reader pass per screen | [S4; S20 considered] |
| Meaning carried by colour alone | Every status = icon + label; money = sign + label | [S3] |
| Dark mode as a naive inversion | Separately validated dark tokens | [S5] |
| Premature or noisy form validation | Validate on blur, clear on fix, re-check on submit | [S6] |
| Fabricated or unverifiable citations in AI answers | Citations come only from platform computations and open the record | [S17; F18 FR-002] |

## 5. Durable trends vs fads

| Topic | Durable | Fad or risky | Evidence |
|---|---|---|---|
| Design tokens | Standard DTCG format across tools | Tool-specific token formats | [S7] |
| Dark mode | OS-following with override; designed per mode | Dark-only or inverted palettes | [S5] |
| Typography | Readable, tabular numerals for data; one display face for warmth | Trendy geometric display faces everywhere | [S16; ANALYSIS] |
| Density | User-selectable comfortable/compact for data-heavy screens | One fixed spacious density | [ANALYSIS] |
| Motion | Short, purposeful transitions; respects reduced motion | Decorative parallax, long entrances | [S2 (WCAG 2.3.3); ANALYSIS] |
| AI-native | Inline citations, visible interpretation, "not in the data" answers, provenance labels | Chat as the main navigation; unlabelled AI output | [S17; ASSUMPTION — from `specs/021-ai-financial-assistant/spec.md`] |
| "Vibe design" | Useful for exploration | Shipping it as production UI | [S10] |

## 6. Usability and accessibility risks (NN/g, Baymard, W3C)

- **NN/g:** AI prototyping output is "good from afar": plausible at a glance, weak on trade-offs and
  component behaviour. Humans must own the design decisions. [S4]
- **NN/g:** dark mode is expected to follow the OS; watch graphics, overlays and contrast. [S5]
- **Baymard:** inline validation helps when it waits for the user to finish, clears as soon as the
  field is fixed, and is backed by checks on submit. A contrary study (UX Movement, undated, excluded)
  favours validating only on submit; we follow Baymard because its testing is larger and current. [S6]
- **W3C:** colour cannot be the only cue (SC 1.4.1); WCAG 2.2 adds focus-not-obscured, target size
  (24×24 px minimum), dragging alternatives, consistent help and accessible authentication, all
  relevant to Truestead's forms, tables and sign-in. [S2, S3]

## 7. Competitor teardown

| Product | What it does well | Where it falls short for Truestead's users | Source |
|---|---|---|---|
| **Copilot Money** | Widely seen as the design leader; fast AI categorisation | Apple-first; web app more limited (as of Mar 2026); no Android; no joint access | [S21] |
| **Monarch Money** | Households and cross-platform; month-in-review summarising spending, cash flow and net worth | No permanent free tier; imported data still needs review | [S22] |
| **YNAB** | A clear method expressed in the UI; structured once learned | Steeper learning curve; spreadsheet feel | [S22] |
| **FOLO** (launched Nov 2025) | Net worth for Indian families across financial and physical assets | New; claims are from launch coverage | [S24] |

INDmoney and Fold were not assessed: no dated, independent source about their design was found, so
they are left out rather than described from vendor marketing.

**Lessons:** [ANALYSIS]
- Take from **Copilot**: speed and polish of the review queue (Truestead's 3-second categorisation
  target makes triage UX central).
- Take from **Monarch**: a monthly "what changed" story (matches F07 US6).
- Take from **YNAB**: one clear mental model. Truestead's is "every number is a fact with proof".

**Where Truestead stands apart:** [ANALYSIS]
- **Proof is visible.** Every figure shows its fact status and evidence. None of the reviewed
  products surfaces this.
- **Unknowns are shown as unknown,** not hidden or treated as zero.
- **Household responsibility** is a first-class view (whose name vs who pays).
- **Self-hosted, with no selling.** No investment upsell and no ads.

## 8. Recommendations on colour and design for usability

These answer the question of which colours and design choices work best for Truestead's users.

1. **Calm, warm neutrals and a deep teal brand colour.** Teal reads as steady and trustworthy
   without the "bank blue" sameness, and leaves green free for success and red free for errors.
   All text pairs reach WCAG AA, most well above it (see brand guidelines §4). [ANALYSIS; contrast computed]
2. **Do not colour spending red.** Money out is normal; colour it like body text with a minus sign.
   Reserve red for errors, overdue items and destructive actions so it keeps its meaning.
   Money in uses green *plus* a plus sign. [S3; ANALYSIS]
3. **Fact status is a badge with an icon and a word,** never a coloured dot alone:
   Verified (check), Derived (calculator), Inferred (pencil), Unknown (question, dashed border). [S3]
4. **Charts use a validated, colour-blind-safe order** (teal, amber, blue, rose, violet), with
   direct labels and a table view. Teal and amber stay distinguishable under red-green colour
   blindness, unlike red and green. [ANALYSIS; palette validated with a CVD simulator]
5. **Fixed-width (tabular) numerals everywhere money appears,** right-aligned in tables, with Indian
   lakh/crore grouping. IBM Plex Sans has tabular figures by default and includes the ₹ sign
   (verified in a browser test, 2026-12-01). [ANALYSIS]
6. **Two densities:** comfortable (default, 48 px rows) and compact (36 px rows) for monthly
   close and triage. [ANALYSIS]
7. **Dark mode follows the OS by default, with a manual override,** using separately validated
   colours. [S5]

## Sources

Tier 1 = official docs and blogs; Tier 2 = research and standards bodies; Tier 3 = practitioner
and news coverage. Dates are publication dates unless marked "updated". All accessed 2026-12-01.

| ID | Title | Publisher | Date | Tier | Key finding (our words) |
|---|---|---|---|---|---|
| S1 | [Spec-driven development with AI: Get started with a new open source toolkit](https://github.blog/news-insights/product-news/spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/) | GitHub | 2025-09-02 | 1 | Spec Kit makes the spec the source of truth for coding agents; design constraints belong in the plan |
| S2 | [WCAG 3.0 Working Draft](https://www.w3.org/TR/2026/DNOTE-wcag-3.0-explainer-20260910/) and [WAI current work](https://www.w3.org/WAI/Technical/Activity) | W3C | 2026-09-10 | 2 | WCAG 3 remains a draft for years; WCAG 2.2 stays in force and is ISO/IEC 40500:2025 |
| S3 | [Understanding SC 1.4.1: Use of Color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) | W3C WAI | updated 2025-09-16 | 2 | Colour must not be the only way information or actions are conveyed |
| S4 | [Good from Afar, But Far from Good: AI Prototyping in Real Design Contexts](https://www.nngroup.com/articles/ai-prototyping/) | Nielsen Norman Group | 2025-10-24 (reviewed 2026-08-19) | 2 | AI prototyping tools follow instructions but lack trade-off judgment and deep component understanding |
| S5 | [Dark Mode: How Users Think About It and Issues to Avoid](https://www.nngroup.com/articles/dark-mode-users-issues/) | Nielsen Norman Group | 2023-08-27 | 2 | Dark mode is expected to follow the OS; pitfalls are invisible graphics and low contrast (older, still foundational) |
| S6 | [Usability Testing of Inline Form Validation](https://baymard.com/blog/inline-form-validation) | Baymard Institute | 2024-01-09 | 2 | Inline validation helps if not premature, clears on fix, and is backed by submit checks |
| S7 | [Design Tokens specification reaches first stable version](https://www.w3.org/community/design-tokens/2025/10/28/design-tokens-specification-reaches-first-stable-version/) | W3C Design Tokens CG | 2025-10-28 | 1 | DTCG 2025.10 is stable and safe to adopt (not a W3C Standard) |
| S8 | [Design systems and AI: Why MCP servers are the unlock](https://www.figma.com/blog/design-systems-ai-mcp/) | Figma | 2025-08-06 | 1 | Design-system context via MCP is what makes agent output on-brand |
| S9 | [Better code, fewer tokens: The benefits of Code Connect in MCP](https://figma.com/blog/the-benefits-of-code-connect-in-mcp) | Figma | 2026-08-05 | 1 | Self-reported: mapped components cut tokens 29.5% and task time 19.6% |
| S10 | [Google upgrades Stitch AI interface development tool](https://siliconangle.com/2026/03/19/google-upgrades-stitch-ai-interface-development-tool/); [Google blog](https://blog.google/innovation-and-ai/models-and-research/google-labs/stitch-ai-ui-design/) | SiliconANGLE; Google | 2026-03-19 | 3; 1 | Stitch adds canvas, voice, flows and a `DESIGN.md` rules file; still beta |
| S11 | [Design systems (v0 docs)](https://v0.app/docs/design-systems) | Vercel | updated 2026-11-27 | 1 | v0 uses a custom shadcn registry for your system; legacy guide superseded by Design Systems 2.0 |
| S12 | [Figma Make](https://www.figma.com/make) and [community thread on library support](https://forum.figma.com/share-your-feedback-26/figma-make-library-support-42423) | Figma | 2025 (forum posts) | 1 / 3 | Official library support on paid plans; users report gaps |
| S13 | [shadcn CLI 3.0 and MCP server](https://ui.shadcn.com/docs/changelog/2025-08-cli-3-mcp) | shadcn/ui | 2025-08 | 1 | MCP lets agents browse and install registry components |
| S14 | [Vercel AI SDK and AI Elements](https://www.infoq.com/news/2025/08/vercel-ai-sdk) | InfoQ | 2025-08 | 3 | AI Elements: shadcn-based chat, message, citation and sources components |
| S15 | [Tailwind CSS v4.0](https://tailwindcss.com/blog/tailwindcss-v4) | Tailwind Labs | 2025-01-22 | 1 | CSS-first `@theme` exposes tokens as CSS variables |
| S16 | [Improving frontend design through Skills](https://claude.com/blog/improving-frontend-design-through-skills) | Anthropic | 2025-11-12 | 1 | Models converge on generic aesthetics; a design skill steers them away |
| S17 | [Citations and Trust in LLM Generated Responses](https://ojs.aaai.org/index.php/AAAI/article/view/34550) | AAAI (Ding et al.) | 2025 | 2 | Citations raise trust even when random; checking bad citations lowers it |
| S18 | [State of the Designer 2026](https://www.figma.com/blog/state-of-the-designer-2026/) | Figma | 2026-02-12 | 2 | 91% of 906 surveyed designers say AI improves their designs |
| S19 | [Figma's 2026 AI report](https://www.figma.com/blog/2026-ai-report/) | Figma | 2026-06-24 | 2 | AI changes how teams collaborate for 41% of respondents (up from 7%) |
| S20 | [Study: AI coding tools do not write accessible code](https://stacker.com/stories/ai/study-ai-coding-tools-do-not-write-accessible-code) | Stacker / AudioEye | 2026-10-13 | 3 | **Considered, not relied on** (vendor study, unconfirmed): all 15 AI-built test sites failed WCAG A |
| S21 | [Copilot Money Review 2026](https://www.thepennyhoarder.com/budgeting/budgeting-copilot-money-review/) | The Penny Hoarder | updated 2026-06-03 | 3 | Design leader on Apple; limited web; no Android or joint access (page has sponsored links) |
| S22 | [Copilot vs Monarch vs YNAB](https://www.asianefficiency.com/technology/copilot-money-vs-monarch-vs-ynab/) | Asian Efficiency | 2026 (year in title only; no date on page) | 3 | Monarch for households; YNAB for a structured method |
| S24 | [FOLO wants to redefine net-worth management for Indian families](https://yourstory.com/2025/11/folo-wants-to-redefine-net-worth-management) | YourStory | 2025-11 (from the URL; page blocked automated reading) | 3 | New Indian family net-worth app covering financial and physical assets |

**Conflicts:**
- **Inline vs on-submit validation.** Baymard [S6] favours inline validation; UX Movement (undated,
  excluded) favours on-submit. We follow Baymard.
- **Fonts.** Anthropic's skill [S16] warns against default fonts such as Inter for distinctiveness.
  We chose IBM Plex Sans, which is distinctive enough and has tabular figures and ₹ built in,
  because readability of numbers outweighs novelty in a finance tool.

**Excluded:** affiliate listicles in search results; undated posts; unconfirmed vendor statistics
(S20 is listed for transparency only); undated vendor pages about INDmoney and Fold.
