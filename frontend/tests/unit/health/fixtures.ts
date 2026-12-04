import type { Component, Explanation, History, HistoryItem, Score, Settings } from "@/lib/health";

export function component(over: Partial<Component> = {}): Component {
  return {
    key: "savings",
    title: "Savings rate",
    status: "known",
    unknown_reason: null,
    unknown_message: null,
    metric: "0.2",
    metric_unit: "ratio",
    score: "80.0",
    weight_pct: "25",
    effective_weight_pct: "25",
    contribution: "20.0",
    is_stale: false,
    stale_accounts: [],
    window: null,
    notes: [],
    gap: null,
    ...over,
  };
}

export function score(over: Partial<Score> = {}): Score {
  return {
    as_of: "2026-11-30",
    is_month_to_date: false,
    status: "complete",
    score: "83.2",
    score_display: 83,
    known_weight_pct: "100",
    completeness_label: "Based on all four parts",
    weakest_component: "debt",
    facts_changed: false,
    settings: { version_no: 1, effective_from: "2026-01-01T00:00:00Z", weights: { savings: "25" } },
    components: [component()],
    guidance_label: "Guidance computed from your recorded data. It is not financial advice.",
    ...over,
  };
}

export function settings(): Settings {
  return {
    version_no: 2,
    effective_from: "2026-11-01T00:00:00Z",
    origin: "edited",
    note: null,
    weights: { savings: "50", debt: "50" },
    bands: [
      {
        component_key: "savings",
        points: [
          { threshold: "0", score: "0" },
          { threshold: "0.2", score: "100" },
        ],
      },
      { component_key: "debt", points: [{ threshold: "0", score: "100" }] },
    ],
  };
}

export function item(over: Partial<HistoryItem> = {}): HistoryItem {
  return {
    month_end: "2026-10-31",
    status: "complete",
    score_display: 70,
    known_weight_pct: "100",
    settings_version_no: 1,
    facts_changed: false,
    components: [],
    ...over,
  };
}

export function history(items: HistoryItem[]): History {
  return { settings_view: "at_time", items, next_cursor: null };
}

export function explanation(over: Partial<Explanation> = {}): Explanation {
  return {
    month_end: "2026-11-30",
    previous_month_end: "2026-10-31",
    settings_view: "at_time",
    settings_changed: false,
    change: 3,
    note: null,
    parts: [
      { component_key: "savings", delta: 5, reason: "Income rose by ₹10,000", input_changes: [] },
      { component_key: "debt", delta: -2, reason: "Loan EMIs rose", input_changes: [] },
      { component_key: "liquidity", delta: 0, reason: "No change", input_changes: [] },
    ],
    ...over,
  };
}
