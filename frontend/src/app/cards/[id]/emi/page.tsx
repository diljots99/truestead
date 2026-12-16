import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";

import { EmiAddForm } from "@/components/cards/CardForms";
import { EmiScreen } from "@/components/cards/CardScreens";
import { EmiPlanCard } from "@/components/cards/EmiPlanCard";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { EmiPlanView } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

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
  if (await newDesignOn()) return <EmiScreen cardId={id} plans={plans.results} add={<EmiAddForm accountId={id} />} />;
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

function OldFrame({ children }: { children: ReactNode }) {
  return (
    <div className="max-w-reading space-y-6">
      <h1 className="font-serif text-3xl font-semibold">EMI plans</h1>
      {children}
    </div>
  );
}

async function Body({ params }: { params: Promise<{ id: string }> }) {
  if (await newDesignOn()) return <PlansView params={params} />;
  return (
    <OldFrame>
      <PlansView params={params} />
    </OldFrame>
  );
}

export default function EmiPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <OldFrame>
          <Skeleton label="Loading the EMI plans" rows={3} />
        </OldFrame>
      }
    >
      <Body params={params} />
    </Suspense>
  );
}
