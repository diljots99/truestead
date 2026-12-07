# Contributing to Truestead

Thank you for helping. Truestead handles people's money, so the bar for correctness is high, but the
process is simple once you know it. This guide covers everything you need.

## Ground rules

1. **Never commit real financial data.** No statements, exports, screenshots of real accounts,
   account numbers, PANs or names of real people. Test data goes only in
   `tests/fixtures/anonymised/`, and it must be invented or fully anonymised. `.gitignore` blocks
   most file types; you are still responsible for what you add.
2. **Never commit secrets.** Use `.env` (ignored) and update `.env.example` with the variable name
   only.
3. **Follow the [constitution](.specify/memory/constitution.md).** Every change must comply with it.
   If you think a principle is wrong, open an issue to propose an amendment rather than working
   around it.
4. **Be kind.** See the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

| Contribution | Where to start |
|---|---|
| Report a bug or a gap in a spec | [Open an issue](../../issues/new/choose) |
| Suggest a feature | Open a feature request; it will be checked against the constitution and the [roadmap](docs/roadmap.md) |
| Improve a spec | Edit the spec, then run `/speckit-clarify` and `/speckit-analyze` (see below) |
| Add a bank or card statement parser | Open an issue first with the bank name and file format; include only an anonymised sample |
| Implement tasks | Pick an unchecked task in a feature's `tasks.md` and say so in an issue to avoid duplicate work |
| Improve docs | Pull requests welcome directly |

## Development setup

The application code arrives with F01. Until then, contributions are to specs and docs. Once it
lands, follow the [F01 quickstart](specs/001-ledger-core/quickstart.md):

- Docker with Compose v2
- Python 3.13 with [uv](https://docs.astral.sh/uv/)
- Node 22 LTS with [pnpm](https://pnpm.io/)
- Optional: [Claude Code](https://claude.com/claude-code) to use the Spec Kit commands

## The spec-driven workflow

Every feature goes through the same steps. You can run them with Claude Code (the commands are in
`.claude/skills/`) or do the equivalent by hand using the templates in `.specify/templates/`.

```text
/speckit-specify   →  spec.md        what and why
/speckit-clarify   →  spec.md        resolve ambiguities (≤ 5 questions)
/speckit-plan      →  plan.md, research.md, data-model.md, contracts/, quickstart.md
/speckit-tasks     →  tasks.md       test-first, traced to requirements
/speckit-analyze   →  report only    must show no CRITICAL or HIGH issues before implementing
/speckit-implement →  code + tests
```

Read [docs/building-with-ai.md](docs/building-with-ai.md) for how this works in practice.

**If you use AI tools**, you are still the author: read and understand every line you submit, make
sure tests prove it works, and mention the tools in your pull request.

## Code standards

These are enforced by CI once code exists; please run them locally first.

- **Money:** `Decimal` / `NUMERIC` only. No floats anywhere near money, in Python or TypeScript.
- **Tests first** for ledger, money and matching code. **100% line and branch coverage**; any
  `pragma: no cover` needs a written justification.
- **Module boundaries:** other modules import only a module's `application` layer. `domain` never
  imports Django. Checked by import-linter.
- **API first:** change `contracts/openapi.yaml` before changing endpoints. Creating POSTs take an
  `Idempotency-Key`; errors use RFC 9457 problem details.
- **Migrations** are reversible and backward-compatible. Every household-owned table has
  `tenant_id NOT NULL` and a row-level security policy.
- **Logs** never contain personal data or account identifiers.
- Python: ruff and mypy (strict). TypeScript: `strict: true`, ESLint and Prettier.

## Commits and pull requests

- Branch from `main`: `feat/f01-split-editor`, `fix/upi-parser-yesb`, `docs/roadmap`.
- Use [Conventional Commits](https://www.conventionalcommits.org/): `feat(ledger): …`,
  `fix(ingestion): …`, `docs: …`, `spec(f04): …`, `test: …`, `chore: …`.
- Reference the feature, requirement or task: `F01`, `FR-020`, `T061`.
- Keep pull requests focused; one task or a small group of related tasks.
- **Open a draft pull request with your first commit** and keep it open and up to date until it
  merges (constitution 1.8.0). Commit in small steps, one coherent change each, push after each
  commit, and merge `main` into your branch often so conflicts stay small. Say in the description
  what is done, what is not, how it was tested and what is deferred.
- Never commit test output, logs or caches. Write them under the system temp directory.
- Fill in the pull request template, including the constitution checklist.
- You are the author of everything you submit, whatever tools helped. Do not add AI tools as
  commit authors or co-authors.

## Reporting security issues

Do not open a public issue. Follow [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
