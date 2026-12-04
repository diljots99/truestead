# Validation results: Financial health score (F13)

Run on fake ports driven by the fixtures in `tests/fixtures/anonymised/f13/` (scenarios 1-8 of the
quickstart), and on the real net worth, loans and cards adapters where those modules exist on main
(scenarios 9, 11 and 12 through the API). No real financial data was used.

## Scenarios

| # | Scenario | Result | Where it is checked |
|---|---|---|---|
| 1 | Hand-computed score | Pass: savings 87.5, debt 81.8, liquidity 63.3, investments 100, score 83, contributions sum to the total | `tests/acceptance/health/test_us1_us2_score.py`, `tests/unit/health/test_scoring.py` |
| 2 | Unknown is not zero | Pass: investments unknown with reason, score 78, partial, "75% of weight known" | same acceptance file, `tests/property/health` |
| 3 | No score below half | Pass: `status: none`, known parts still listed | same |
| 4 | Zero income | Pass: savings and debt unknown, never 0 or infinite | same, `tests/unit/health/test_metrics.py` |
| 5 | Stale inputs | Pass: parts marked stale with the account named, score unchanged | same, `tests/integration/health/test_adapters.py` |
| 6 | Settings | Pass: new version recomputes; weights totalling 99 refused with the difference; changed band used; reset restores defaults as a new version; changes audited | `tests/integration/health/test_settings_api.py` |
| 7 | Optional components | Pass: giving credit utilisation a weight includes it (lower is better); weights must still total 100 | same |
| 8 | Gaps | Pass: liquidity gap 3,00,690.00, debt gap 13,115 lower; no gap at 100; gap text passes the no-action deny-list | `tests/unit/health/test_gaps.py`, acceptance file |
| 9 | History and explanation | Pass against fixtures: 12 month-ends, each equals a fresh computation; explanation parts sum exactly to the change; `facts_changed` flagged with the stored snapshot untouched. Not run against the real dashboard (F07 does not consume the summary yet) | `tests/acceptance/health/test_us4_history.py`, `tests/integration/health/test_snapshots.py` |
| 10 | Month-to-date | Pass: labelled month-to-date, window shows the completed months used | acceptance file |
| 11 | Scope and basis | Pass: member requesting household scope gets 403; member scope shows their figures; legal basis marks items held by others | `tests/integration/health/test_adapters.py`, isolation test |
| 12 | Isolation | Pass: every endpoint refuses cross-tenant and cross-member access | `tests/isolation/test_health_isolation.py` |

Other checks: contract tests against `contracts/openapi.yaml` (`tests/contract/test_health_contract.py`
and the schema test), log and problem-detail scrubbing, no outbound network calls
(`tests/integration/health/test_snapshots.py`), performance targets
(`tests/performance/health/test_health_performance.py`: score under 1 s, history under 500 ms,
settings save under 1 s; passed).

## Time

Estimate before the first run: about 60 s for the health backend suite with `-n 4`. Actual: about 36 s
for 154 tests (unit, property, integration, acceptance, contract, isolation). Frontend health tests: under 2 s.

## Deviations to know about

- **Attribution allocator.** The change explanation uses a generic largest-remainder splitter in
  `pfm/health/domain/attribution.py` rather than `pfm.common.allocation`, because that helper is typed
  for money and the score parts are whole points. The parts still sum exactly to the change.
- **No essential-spend marking on main.** Categorisation (005) has no essential attribute yet, so
  liquidity uses the plan's fallback (average of total outflow) and says so in a note.
- **Card EMIs.** Card EMI plans are counted at their instalment amount; interest and fees on cards
  are not modelled.
- **Q14** stays open: the plan default is used. Q2-Q13 and Q15 are at their defaults.
- **Providers not built** (insurance targets, credit score, goals) return `Unknown(provider_not_available)`.
- **Frontend tests live in `frontend/tests/unit/health/`** because the Vitest config only includes
  `tests/unit`. The pages under `src/app/health-score/` are covered by e2e, like the other features.
