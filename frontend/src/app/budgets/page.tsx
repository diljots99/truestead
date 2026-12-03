import type { Metadata } from "next";
import { Suspense } from "react";

import { BudgetsOverview, type OverviewData } from "@/components/budgets/BudgetsOverview";
import { PeriodSummaryCard, type PeriodSummary } from "@/components/budgets/PeriodSummaryCard";
import { RolloverSettings, type RolloverRule } from "@/components/budgets/RolloverSettings";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed, loadChoices } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Budgets" };

async function Budgets({ scope }: { scope: "household" | "personal" }) {
  const [overview, summary, rollover, choices] = await Promise.all([
    serverGet<OverviewData>(`/budgets/overview?scope=${scope}`),
    serverGet<PeriodSummary>("/budgets/period-summary"),
    serverGet<{ results: RolloverRule[] }>("/budgets/rollover"),
    loadChoices(),
  ]);
  if (!overview || !choices) return <LoadFailed what="your budgets" />;
  return (
    <div className="space-y-8">
      {summary ? <PeriodSummaryCard summary={summary} categories={choices} /> : null}
      <BudgetsOverview data={overview} categories={choices} scope={scope} />
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Carry over what is left</h2>
        <RolloverSettings rules={rollover?.results ?? []} categories={choices} canSetHousehold={scope === "household"} />
      </section>
    </div>
  );
}

export default async function BudgetsPage({ searchParams }: { searchParams: Promise<{ scope?: string }> }) {
  const { scope } = await searchParams;
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Budgets</h1>
      <p className="max-w-reading text-fg-secondary">
        Plan is what you set. Actual is what you spent. Uncategorised spending is not in any budget until you categorise it.
      </p>
      <Suspense fallback={<Skeleton label="Loading your budgets" />}>
        <Budgets scope={scope === "personal" ? "personal" : "household"} />
      </Suspense>
    </div>
  );
}
