"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Money } from "@/components/Money";
import { BudgetCard } from "@/components/plan/BudgetCard";
import { Alert } from "@/components/ui/Alert";
import { LinkButton } from "@/components/ui/Page";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { type CategoryChoice, f05, inr } from "@/lib/f05";
import { type BudgetRow, BudgetMeter } from "./BudgetMeter";

export interface OverviewData {
  period_start: string;
  period_end: string;
  budgets: BudgetRow[];
  unbudgeted: { category_id: string; name: string; actual: string }[];
  uncategorised: string | null;
}

function monthLabel(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });
}

/**
 * The month's budgets with Plan and Actual, the spending nobody budgeted for, and the amount still
 * uncategorised (FR-009, SC-009). A scope switch picks household or personal budgets.
 */
export function BudgetsOverview({
  data,
  categories,
  scope,
  newDesign = false,
}: {
  data: OverviewData;
  categories: CategoryChoice[];
  scope: "household" | "personal";
  newDesign?: boolean;
}) {
  const router = useRouter();
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const name = (id: string) => categories.find((c) => c.category_id === id)?.name ?? "Category";

  async function save() {
    setError(null);
    const result = await f05(
      "POST",
      "/budgets",
      { category_id: category, amount, period_start: data.period_start, scope },
      "Couldn't save that budget. Check the amount and try again.",
    );
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setCategory("");
    setAmount("");
    router.refresh();
  }

  return (
    <div className="space-y-6">
      {newDesign ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-fg-secondary">{monthLabel(data.period_start)}</p>
          <LinkButton href="#set-budget" primary>
            New budget
          </LinkButton>
        </div>
      ) : null}
      <div className="flex gap-2" role="group" aria-label="Whose budgets">
        {(["household", "personal"] as const).map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={scope === s}
            onClick={() => router.push(`/budgets?scope=${s}`)}
            className={scope === s ? BUTTON_PRIMARY : BUTTON_SECONDARY}
          >
            {s === "household" ? "Household" : "Mine"}
          </button>
        ))}
      </div>
      {data.budgets.length === 0 ? (
        <div className="rounded-card border border-line-subtle bg-surface p-6">
          <h2 className="text-xl font-semibold">No budgets for this month</h2>
          <p className="text-fg-secondary">Set one below, or copy last month&apos;s from the new month panel.</p>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.budgets.map((b) => (
            <li key={b.id}>
              {newDesign ? <BudgetCard label={name(b.category_id)} row={b} /> : <BudgetMeter label={name(b.category_id)} row={b} />}
            </li>
          ))}
        </ul>
      )}
      {data.unbudgeted.length > 0 ? (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Spending with no budget</h2>
          <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
            {data.unbudgeted.map((u) => (
              <li key={u.category_id} className="flex justify-between px-4 py-2">
                <span>{u.name}</span>
                <Money value={inr(u.actual)} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {data.uncategorised ? (
        <p className="rounded-card border border-line-subtle bg-surface-sunken p-3 text-sm">
          Uncategorised: <Money value={inr(data.uncategorised)} /> is not in any budget until you categorise it.
        </p>
      ) : null}
      <form
        id="set-budget"
        className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <h2 className="text-lg font-semibold">Set a budget</h2>
        {error ? (
          <Alert tone="danger" title="Budget not saved" live>
            {error}
          </Alert>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <label htmlFor="budget-category" className="block text-sm font-medium">
              Category
            </label>
            <select id="budget-category" value={category} onChange={(e) => setCategory(e.target.value)} className={FIELD}>
              <option value="">Choose a category</option>
              {categories.map((c) => (
                <option key={c.category_id} value={c.category_id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="budget-amount" className="block text-sm font-medium">
              Plan for the month (₹)
            </label>
            <input id="budget-amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} className={FIELD} />
          </div>
        </div>
        <button type="submit" disabled={!category || !amount} className={BUTTON_PRIMARY}>
          Save budget
        </button>
      </form>
    </div>
  );
}
