import type { Metadata } from "next";
import { Suspense } from "react";

import { HorizonCards } from "@/components/forecast/HorizonCards";
import { FlagCard } from "@/components/forecast/FlagCard";
import { NoForecast } from "@/components/forecast/NoForecast";
import { PositionCard } from "@/components/forecast/PositionCard";
import { ProjectionChart } from "@/components/forecast/ProjectionChart";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { RefreshButton } from "@/components/forecast/RefreshButton";
import { StaleRunAlert } from "@/components/forecast/StaleRunAlert";
import { YearEndSavingsCard } from "@/components/forecast/YearEndSavingsCard";
import { ForecastOverviewBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { BalancePoint, Overview, Position, YearEnd } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "Where your money is heading" };

async function OverviewView() {
  const [overview, series, position, year] = await Promise.all([
    forecastGet<Overview>(""),
    forecastGet<{ points: BalancePoint[] }>("/balances?granularity=month_end"),
    forecastGet<Position>("/six-month-position"),
    forecastGet<YearEnd>("/year-end-savings"),
  ]);
  if (overview === null) return <NoForecast />;
  const total = (series?.points ?? []).filter((p) => p.series === "total_responsibility");
  if (await newDesignOn()) return <ForecastOverviewBody overview={overview} points={total} position={position} year={year} />;
  return (
    <div className="space-y-6">
      <ProjectionLabel assumptionsUrl="/forecast/assumptions" />
      <StaleRunAlert provenance={overview} />
      {overview.warnings.map((w) => (
        <Alert key={`${w.code}-${w.account_id}`} tone="warning" title={w.text} />
      ))}
      <HorizonCards horizons={overview.horizons} />
      <ProjectionChart points={total} flagDates={overview.flags.map((f) => f.first_breach_date)} />
      {overview.flags.length > 0 ? (
        <section className="space-y-3">
          <h2 className="font-medium">Shortfalls to look at</h2>
          {overview.flags.map((f) => (
            <FlagCard key={`${f.account_id}-${f.first_breach_date}`} flag={f} />
          ))}
        </section>
      ) : (
        <p className="text-sm text-fg-secondary">No shortfalls are projected.</p>
      )}
      {position ? <PositionCard position={position} /> : null}
      {year ? <YearEndSavingsCard year={year} /> : null}
      <RefreshButton />
    </div>
  );
}

export default function ForecastPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Where your money is heading</h1>
      <Suspense fallback={<Skeleton label="Loading the forecast" rows={5} />}>
        <OverviewView />
      </Suspense>
    </div>
  );
}
