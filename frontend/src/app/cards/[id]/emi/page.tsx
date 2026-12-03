import type { Metadata } from "next";
import { Suspense } from "react";

import { EmiPlanCard } from "@/components/cards/EmiPlanCard";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { EmiPlanView } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";

export const metadata: Metadata = { title: "EMI plans" };

async function PlansView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const plans = await cardsGet<{ results: EmiPlanView[] }>(`/cards/${id}/emi-plans`);
  if (!plans) {
    return (
      <Alert tone="warning" title="Couldn't load the EMI plans">
        Try again in a moment.
      </Alert>
    );
  }
  if (plans.results.length === 0) {
    return <p className="text-fg-secondary">This card has no EMI plans.</p>;
  }
  return (
    <div className="space-y-4">
      {plans.results.map((plan) => (
        <EmiPlanCard key={plan.id} plan={plan} />
      ))}
    </div>
  );
}

export default function EmiPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <div className="max-w-reading space-y-6">
      <h1 className="font-serif text-3xl font-semibold">EMI plans</h1>
      <Suspense fallback={<Skeleton label="Loading the EMI plans" rows={3} />}>
        <PlansView params={params} />
      </Suspense>
    </div>
  );
}
