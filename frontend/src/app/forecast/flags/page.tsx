import type { Metadata } from "next";
import { Suspense } from "react";

import { FlagCard } from "@/components/forecast/FlagCard";
import { NoForecast } from "@/components/forecast/NoForecast";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { FlagsBody } from "@/components/plan/ForecastBodies";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { Flag } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Projected shortfalls" };

async function FlagsView() {
  const [page, accounts] = await Promise.all([
    forecastGet<{ results: Flag[] }>("/flags"),
    serverGet<{ results: { id: string; nickname: string }[] }>("/financial-accounts"),
  ]);
  if (page === null) return <NoForecast />;
  if (await newDesignOn()) {
    const list = (accounts?.results ?? []).map((a) => ({ id: a.id, name: a.nickname }));
    return <FlagsBody flags={page.results} accounts={list} names={new Map(list.map((a) => [a.id, a.name]))} />;
  }
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      {page.results.length === 0 ? (
        <p className="text-sm text-fg-secondary">No shortfalls are projected.</p>
      ) : (
        page.results.map((f) => (
          <FlagCard key={`${f.account_id}-${f.first_breach_date}`} flag={f} heading="h2" />
        ))
      )}
    </div>
  );
}

export default function FlagsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Projected shortfalls</h1>
      <Suspense fallback={<Skeleton label="Loading shortfalls" rows={3} />}>
        <FlagsView />
      </Suspense>
    </div>
  );
}
