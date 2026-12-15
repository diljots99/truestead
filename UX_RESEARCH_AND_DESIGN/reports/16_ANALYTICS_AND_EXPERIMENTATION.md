# Measurement plan

On-device or self-hosted counting only; never record amounts, names, descriptions or ids (constitution X).

| HEART | Signal | Metric | Baseline | Target | Guardrail |
|---|---|---|---|---|---|
| Happiness | trust | SUS, SEQ | none | set after first test | |
| Engagement | book kept current | weeks with a review | none | 3 of 4 | time spent does not rise |
| Adoption | new paths used | search and bulk use | none | set later | |
| Retention | monthly return | month closes | none | every month | |
| Task success | queue cleared | completed over started; undo rate | none | 90% or more | later corrections |

Events: `task_started`, `task_completed`, `task_abandoned`, `validation_error`, `search_performed`,
`filter_applied`, `empty_result_encountered`, `error_recovered`, `undo_used`.

**A/B testing is not recommended:** one household gives no statistical power. Compare before and after with the
same tasks (`15`).
