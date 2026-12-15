import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { FilteredUpcoming } from "@/components/obligations/FilteredUpcoming";
import { UpcomingTable } from "@/components/obligations/UpcomingTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { householdToday } from "@/lib/dates";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import type { UpcomingList } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Coming up" };

async function UpcomingView({ horizon }: { horizon: number }) {
  const data = await obligationsGet<UpcomingList>("/upcoming", { horizon_days: String(horizon) });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load what is coming up">
        Try again in a moment.
      </Alert>
    );
  }
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  return (
    <div className="space-y-4">
      <HorizonLinks current={horizon} />
      <p className="text-fg-secondary">
        Known so far: <Money value={data.known_total} />
        {data.unknown_amount_count > 0
          ? `, plus ${data.unknown_amount_count} ${data.unknown_amount_count === 1 ? "bill" : "bills"} with no amount yet`
          : ""}
      </p>
      {newDesign ? <FilteredUpcoming items={data.items} today={householdToday()} /> : <UpcomingTable items={data.items} />}
    </div>
  );
}

async function Horizon({ searchParams }: { searchParams: Promise<{ horizon_days?: string }> }) {
  const { horizon_days } = await searchParams;
  const days = Number(horizon_days);
  return <UpcomingView horizon={[7, 30, 90].includes(days) ? days : 30} />;
}

export default function UpcomingPage({ searchParams }: { searchParams: Promise<{ horizon_days?: string }> }) {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Coming up</h1>
      <Suspense fallback={<Skeleton label="Loading what is coming up" rows={4} />}>
        <Horizon searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
