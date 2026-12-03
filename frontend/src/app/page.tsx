import type { Metadata } from "next";
import { Suspense } from "react";

import { DashboardHome } from "@/components/networth/DashboardHome";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Dashboard } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "Your household at a glance" };

async function HomeView({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [data, controls] = await Promise.all([
    dashboardGet<Dashboard>("", chosen, "mark_viewed=true"),
    Controls({ path: "/", chosen }),
  ]);
  return (
    <div className="space-y-6">
      {controls}
      {data ? (
        <DashboardHome data={data} />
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
