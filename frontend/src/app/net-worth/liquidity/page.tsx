import type { Metadata } from "next";
import { Suspense } from "react";

import { LiquidityScreen } from "@/components/home/LiquidityScreen";
import { LiquidityView } from "@/components/networth/LiquidityView";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Liquidity } from "@/lib/networth";
import { tenantMoney } from "@/lib/homeAttention";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "What is available" };

async function View({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [data, controls] = await Promise.all([
    dashboardGet<Liquidity>("/liquidity", chosen),
    Controls({ path: "/net-worth/liquidity", chosen }),
  ]);
  return (
    <div className="space-y-6">
      {controls}
      {data ? (
        <LiquidityView liquidity={data} />
      ) : (
        <Alert tone="danger" title="Couldn't load what is available">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

async function NewView({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const today = await requestToday();
  const [data, controls, money] = await Promise.all([
    dashboardGet<Liquidity>("/liquidity", chosen),
    Controls({ path: "/net-worth/liquidity", chosen, note: { today } }),
    tenantMoney(),
  ]);
  return <LiquidityScreen controls={controls} liquidity={data} deposits={money?.deposits ?? null} />;
}

export default async function LiquidityPage({ searchParams }: { searchParams: SearchParams }) {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading what is available" rows={4} />}>
        <NewView searchParams={searchParams} />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What is available</h1>
      <Suspense fallback={<Skeleton label="Loading what is available" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
