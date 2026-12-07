"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";
import type { WhatIfResult } from "@/lib/tax";

const KINDS = [
  { value: "deduction", label: "A deduction" },
  { value: "income", label: "Extra income" },
  { value: "exemption", label: "An exemption" },
];

/** "What if I did this?": runs a scenario in memory. Nothing is saved or recorded. */
export function WhatIfPanel({
  person,
  year,
  sections,
}: {
  person: string;
  year: number;
  sections: { id: string; name: string }[];
}) {
  const [kind, setKind] = useState("deduction");
  const [section, setSection] = useState(sections[0]?.id ?? "");
  const [amount, setAmount] = useState("");
  const [result, setResult] = useState<WhatIfResult | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function run() {
    const parsed = parseAmountInput(amount);
    if (!parsed) {
      setProblem("Enter the amount as a number, for example 50,000.");
      return;
    }
    setProblem(null);
    const response = await fetch(`/api/v1/tax/people/${person}/what-ifs?financial_year=${year}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify({
        items: [
          { kind, section: kind === "income" ? null : section, amount: { amount: parsed, currency: "INR" } },
        ],
      }),
    });
    const body = (await response.json().catch(() => null)) as unknown;
    if (!response.ok) {
      setProblem(problemText(body, "Couldn't work that out. Try again in a moment."));
      return;
    }
    setResult(body as WhatIfResult);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="text-sm text-fg-secondary">What would you add?</span>
          <select className={FIELD} value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map((k) => (
              <option key={k.value} value={k.value}>
                {k.label}
              </option>
            ))}
          </select>
        </label>
        {kind === "income" ? null : (
          <label className="block">
            <span className="text-sm text-fg-secondary">Section</span>
            <select className={FIELD} value={section} onChange={(e) => setSection(e.target.value)}>
              {sections.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="block">
          <span className="text-sm text-fg-secondary">Amount in rupees</span>
          <input
            className={FIELD}
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <button type="button" className={BUTTON_PRIMARY} onClick={run}>
          Work it out
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
      {result ? (
        <div className="space-y-3">
          <Alert tone="info" title={result.scenario_label}>
            Nothing here is saved or recorded.
          </Alert>
          <ul className="space-y-1">
            {result.regimes.map((r) => (
              <li key={r.regime}>
                Under the {r.regime} regime: tax goes from <Money value={r.base_tax} /> to{" "}
                <Money value={r.scenario_tax} /> (change <Money value={r.change} />
                ).
                {r.unavailable_items.length > 0
                  ? ` Not available here: ${r.unavailable_items.join(", ")}.`
                  : ""}
              </li>
            ))}
          </ul>
          {result.lower_regime_changed ? (
            <p>
              This would make the {result.lower_regime_scenario} regime the lower one, instead of the{" "}
              {result.lower_regime_base} regime.
            </p>
          ) : null}
          {result.no_benefit.map((n) => (
            <p key={n.label}>
              {n.label}: {n.reason}
            </p>
          ))}
        </div>
      ) : null}
    </div>
  );
}
