import type { Metadata } from "next";
import { Suspense } from "react";

import { DisposableIncomeTable } from "@/components/forecast/DisposableIncomeTable";
import { NoForecast } from "@/components/forecast/NoForecast";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { DisposableBody } from "@/components/plan/DisposableBody";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { DisposableMonth } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "What is left each month" };

type Search = Promise<Record<string, string | string[] | undefined>>;

async function DisposableView({ searchParams }: { searchParams: Search }) {
  const q = await searchParams;
  const asked = Array.isArray(q.view) ? q.view[0] : q.view;
  const view = asked === "monthly_equivalent" ? "monthly_equivalent" : "actual_month";
  const body = await forecastGet<{ view: string; months: DisposableMonth[] }>(
    `/disposable-income?view=${view}`,
  );
  if (body === null) return <NoForecast />;
  if (await newDesignOn()) return <DisposableBody months={body.months} view={body.view} />;
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <DisposableIncomeTable months={body.months} view={body.view} />
    </div>
  );
}

export default function DisposablePage({ searchParams }: { searchParams: Search }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What is left each month</h1>
      <Suspense fallback={<Skeleton label="Loading disposable income" rows={4} />}>
        <DisposableView searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
