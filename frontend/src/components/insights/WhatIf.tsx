"use client";

import Decimal from "decimal.js";
import { useState } from "react";

import { Money } from "@/components/Money";
import { rupees } from "@/components/reports/categoryMath";
import { FIELD } from "@/components/ui/field";

/** "What if I spend less on this?": a sum done on screen, kept nowhere. Amounts are per month. */
export function WhatIf({
  categories,
  average,
  income,
  cash,
}: {
  categories: { name: string; monthly: string }[];
  average: string;
  income: string;
  cash: string | null;
}) {
  const [name, setName] = useState(categories[0]?.name ?? "");
  const [percent, setPercent] = useState("10");
  if (categories.length === 0) return <p className="text-fg-secondary">No spending to plan with.</p>;
  const chosen = categories.find((c) => c.name === name) ?? categories[0];
  const pct = Math.min(100, Math.max(0, Number(percent) || 0));
  const saved = new Decimal(chosen.monthly).times(pct).div(100);
  const before = new Decimal(average);
  const after = before.minus(saved);
  const earned = new Decimal(income);
  const kept = (spend: Decimal) => earned.minus(spend).div(earned).times(100).toDecimalPlaces(0).toString();
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1 text-sm">
          <span className="block text-fg-secondary">Category</span>
          <select className={FIELD} value={chosen.name} onChange={(e) => setName(e.target.value)}>
            {categories.map((c) => (
              <option key={c.name}>{c.name}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="block text-fg-secondary">Spend this much less (%)</span>
          <input className={FIELD} type="number" min={0} max={100} step={5} inputMode="numeric" value={percent} onChange={(e) => setPercent(e.target.value)} />
        </label>
      </div>
      <p role="status">
        Spending {pct}% less on <b>{chosen.name}</b> keeps <Money value={rupees(saved)} /> a month, <Money value={rupees(saved.times(12))} /> a year.
        {earned.gt(0) ? ` You would keep ${kept(after)}% of income instead of ${kept(before)}%.` : ""}
        {cash !== null && after.gt(0) && before.gt(0)
          ? ` Your cash would cover ${new Decimal(cash).div(after).toFixed(1)} months instead of ${new Decimal(cash).div(before).toFixed(1)}.`
          : ""}
      </p>
    </div>
  );
}
