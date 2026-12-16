import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { OverviewHeader, type Overview } from "@/components/goals/OverviewHeader";
import { ReorderList } from "@/components/goals/ReorderList";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { GoalsBody } from "@/components/plan/GoalsBody";
import type { Goal } from "@/lib/goals";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Goals" };

async function View() {
  const [page, overview] = await Promise.all([
    serverGet<{ items: Goal[] }>("/goals?status=active&status=achieved"),
    serverGet<Overview>("/goals/overview"),
  ]);
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load your goals">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <GoalsBody goals={page.items} overview={overview} />;
  return (
    <div className="space-y-6">
      {overview ? <OverviewHeader overview={overview} /> : null}
      {page.items.length === 0 ? (
        <p className="text-fg-secondary">
          No goals yet. A goal is a target amount and a date, backed by money you already track.
        </p>
      ) : (
        <ReorderList goals={page.items} canReorder />
      )}
    </div>
  );
}

export default async function GoalsPage() {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="font-serif text-3xl font-semibold">Goals</h1>
        {newDesign ? null : (
          <div className="flex gap-4 text-sm">
            <Link className="text-fg-link underline" href="/goals/new">New goal</Link>
            <Link className="text-fg-link underline" href="/goals/settings">Growth assumptions</Link>
          </div>
        )}
      </div>
      <Suspense fallback={<Skeleton label="Loading your goals" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
