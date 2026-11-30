## What and why

<!-- One or two sentences. Link the feature, requirement or tasks, e.g. F01 · FR-020 · T061. -->

Closes #

## How it was tested

<!-- Tests added or changed, commands run, scenarios from quickstart.md. -->

## Notes for reviewers

<!-- Anything reviewers should look at closely, and what you checked yourself. -->


## Checklist

- [ ] No real financial or personal data, and no secrets, anywhere in this change
- [ ] Complies with the [constitution](../.specify/memory/constitution.md); any deviation is justified in the plan's Complexity Tracking
- [ ] Spec, plan, tasks and API contract updated if behaviour changed; `/speckit-analyze` shows no CRITICAL or HIGH issues
- [ ] Tests written first for ledger, money or matching code
- [ ] 100% line and branch coverage holds; any `pragma: no cover` is justified
- [ ] Money uses `Decimal` / decimal strings only; no floats
- [ ] Migrations are reversible; new household tables have `tenant_id NOT NULL` and RLS
- [ ] Completed tasks are checked off in `tasks.md`
