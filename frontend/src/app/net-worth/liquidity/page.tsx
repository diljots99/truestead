import type { Metadata } from "next";
import { Suspense } from "react";

import { LiquidityView } from "@/components/networth/LiquidityView";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Liquidity } from "@/lib/networth";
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

export default function LiquidityPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What is available</h1>
      <Suspense fallback={<Skeleton label="Loading what is available" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
