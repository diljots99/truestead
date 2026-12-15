import type { Metadata } from "next";
import { Suspense } from "react";

import { DashboardHome } from "@/components/networth/DashboardHome";
import { NewHomeSummary } from "@/components/networth/NewHomeSummary";
import { serverGet } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Dashboard } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "Your household at a glance" };

async function HomeView({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const newDesign = await newDesignOn();
  const [data, controls, triage, proposals] = await Promise.all([
    dashboardGet<Dashboard>("", chosen, "mark_viewed=true"),
    Controls({ path: "/", chosen }),
    newDesign ? serverGet<{ count: number }>("/triage/summary") : null,
    newDesign ? serverGet<unknown>("/transfer-proposals") : null,
  ]);
  const proposalCount = Array.isArray(proposals)
    ? proposals.length
    : Array.isArray((proposals as { results?: unknown[] } | null)?.results)
      ? (proposals as { results: unknown[] }).results.length
      : null;
  return (
    <div className="space-y-6">
      {controls}
      {data ? (
        newDesign ? (
          <NewHomeSummary data={data} waiting={{ uncategorised: triage?.count ?? null, transfers: proposalCount }} />
        ) : (
          <DashboardHome data={data} />
        )
      ) : (
        <Alert tone="danger" title="Couldn't load your dashboard">
          Try again in a moment. Nothing was changed.
        </Alert>
      )}
    </div>
  );
}

export default function Home({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Your household at a glance</h1>
      <Suspense fallback={<Skeleton label="Loading your dashboard" rows={5} />}>
        <HomeView searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
