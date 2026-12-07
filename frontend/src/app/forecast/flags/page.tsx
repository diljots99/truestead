import type { Metadata } from "next";
import { Suspense } from "react";

import { FlagCard } from "@/components/forecast/FlagCard";
import { NoForecast } from "@/components/forecast/NoForecast";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Flag } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "Projected shortfalls" };

async function FlagsView() {
  const page = await forecastGet<{ results: Flag[] }>("/flags");
  if (page === null) return <NoForecast />;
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
