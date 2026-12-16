import type { Metadata } from "next";
import { Suspense } from "react";

import { CapacityBreakdown } from "@/components/optimizer/CapacityBreakdown";
import { Evaluator } from "@/components/optimizer/Evaluator";
import { LoanCostTable } from "@/components/optimizer/LoanCostTable";
import { AssumptionsPanel } from "@/components/optimizer/AssumptionsPanel";
import { OptimizerBody } from "@/components/plan/OptimizerBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Capacity, LoanCostsResponse } from "@/lib/optimizer";
import { optimizerGet } from "@/lib/optimizerApi";

export const metadata: Metadata = { title: "Prepay your loans" };

async function OptimizerView() {
  const [capacity, costs] = await Promise.all([
    optimizerGet<Capacity>("/capacity"),
    optimizerGet<LoanCostsResponse>("/loan-costs"),
  ]);
  if (capacity === null || costs === null) {
    return (
      <Alert tone="warning" title="We couldn't load this just now">
        Check your connection and refresh the page.
      </Alert>
    );
  }
  if (await newDesignOn()) return <OptimizerBody capacity={capacity} costs={costs} />;
  const safe = capacity.unknown_parts.length === 0 ? capacity.capacity.amount : "";
  return (
    <div className="space-y-8">
      <CapacityBreakdown capacity={capacity} />
      <section aria-labelledby="optimizer-costs" className="space-y-3">
        <h2 id="optimizer-costs" className="font-medium">
          What each loan really costs you
        </h2>
        {(costs.notes ?? []).map((n) => (
          <p key={n} className="text-sm text-fg-secondary">
            {n}
          </p>
        ))}
        <LoanCostTable costs={costs.loan_costs} />
      </section>
      <Evaluator defaultAmount={safe} />
      <AssumptionsPanel assumptions={costs.assumptions} disclaimer={costs.disclaimer} />
    </div>
  );
}

export default async function OptimizerPage() {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Prepay your loans</h1>
      {newDesign ? null : (
        <p className="text-sm text-fg-secondary">
        Compare ways to use spare money on your loans. This is guidance: you make any prepayment with your
        lender.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Working out what you can prepay" rows={5} />}>
        <OptimizerView />
      </Suspense>
    </div>
  );
}
