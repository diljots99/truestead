import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ScenarioCreate } from "@/components/forecast/ForecastForms";
import { ScenariosBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "What-if scenarios" };

async function ScenarioList() {
  const page = await forecastGet<{ results: { id: string; name: string; note: string | null }[] }>(
    "/scenarios",
  );
  const rows = page?.results ?? [];
  if (await newDesignOn()) return <ScenariosBody scenarios={rows} />;
  return rows.length === 0 ? (
    <p className="text-sm text-fg-secondary">No scenarios yet.</p>
  ) : (
    <ul className="space-y-2">
      {rows.map((s) => (
        <li key={s.id}>
          <Link
            className="text-fg-link underline hover:text-fg-link-hover"
            href={`/forecast/scenarios/${s.id}`}
          >
            {s.name}
          </Link>
          {s.note ? <span className="text-sm text-fg-secondary"> — {s.note}</span> : null}
        </li>
      ))}
    </ul>
  );
}

export default async function ScenariosPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <h1 className="font-serif text-3xl font-semibold">What-if scenarios</h1>
        <Suspense fallback={<Skeleton label="Loading scenarios" rows={3} />}>
          <ScenarioList />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What-if scenarios</h1>
      <p className="text-sm text-fg-secondary">
        A scenario is a what-if kept apart from your forecast. It never changes the forecast itself.
      </p>
      <ScenarioCreate />
      <Suspense fallback={<Skeleton label="Loading scenarios" rows={3} />}>
        <ScenarioList />
      </Suspense>
    </div>
  );
}
