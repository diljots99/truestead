import type { Metadata } from "next";
import { Suspense } from "react";

import { BudgetMeter, type BudgetRow } from "@/components/budgets/BudgetMeter";
import { BudgetTransactions, type BudgetTransaction } from "@/components/budgets/BudgetTransactions";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed, loadChoices } from "@/lib/f05-server";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { BudgetDetailBody } from "@/components/plan/BudgetDetailBody";

export const metadata: Metadata = { title: "Budget" };

async function Detail({ id, newDesign }: { id: string; newDesign: boolean }) {
  const [row, txns, choices] = await Promise.all([
    serverGet<BudgetRow>(`/budgets/${id}`),
    serverGet<{ results: BudgetTransaction[] }>(`/budgets/${id}/transactions`),
    loadChoices(),
  ]);
  if (!row || !txns || !choices) return <LoadFailed what="this budget" />;
  const label = choices.find((c) => c.category_id === row.category_id)?.name ?? "Budget";
  if (newDesign) return <BudgetDetailBody label={label} row={row} transactions={txns.results} />;
  return (
    <div className="space-y-4">
      <BudgetMeter label={label} row={row} />
      <h2 className="text-lg font-semibold">What counts toward Actual</h2>
      <BudgetTransactions rows={txns.results} />
    </div>
  );
}

export default async function BudgetPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Budget</h1>
      <Suspense fallback={<Skeleton label="Loading this budget" />}>
        <Detail id={id} newDesign={newDesign} />
      </Suspense>
    </div>
  );
}
