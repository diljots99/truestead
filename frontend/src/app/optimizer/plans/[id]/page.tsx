import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlanView } from "@/components/optimizer/PlanView";
import { PlanBody } from "@/components/plan/OptimizerBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { LoanCostsResponse, Plan } from "@/lib/optimizer";
import { optimizerGet } from "@/lib/optimizerApi";

export const metadata: Metadata = { title: "Prepayment plan" };

async function PlanLoader({ id }: { id: string }) {
  const [plan, costs] = await Promise.all([
    optimizerGet<Plan>(`/plans/${id}`),
    optimizerGet<LoanCostsResponse>("/loan-costs"),
  ]);
  if (plan === null) notFound();
  const names = new Map((costs?.loan_costs ?? []).map((c) => [c.loan_id, c.label]));
  if (await newDesignOn()) return <PlanBody plan={plan} nameOf={(loanId) => names.get(loanId) ?? "A loan"} />;
  return <PlanView plan={plan} nameOf={(loanId) => names.get(loanId) ?? "A loan"} />;
}

export default async function PlanPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <div className="space-y-4">
      <Suspense fallback={<Skeleton label="Loading the plan" rows={4} />}>
        <PlanLoader id={id} />
      </Suspense>
    </div>
  );
}
