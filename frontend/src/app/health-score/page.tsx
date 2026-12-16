import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { HealthScreen } from "@/components/home/HealthScreen";
import { ComponentCard } from "@/components/health/ComponentCard";
import { ScoreGauge } from "@/components/health/ScoreGauge";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { Score } from "@/lib/health";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Financial health score" };

async function View() {
  const score = await serverGet<Score>("/health-score");
  const parts = score
    ? [...score.components].sort(
        (a, b) => Number(b.key === score.weakest_component) - Number(a.key === score.weakest_component),
      )
    : [];
  return (
    <div className="space-y-6">
      <ScoreGauge score={score} />
      {score ? (
        <>
          <p className="text-sm text-fg-secondary">{score.guidance_label}</p>
          <div className="grid gap-4 md:grid-cols-2">
            {parts.map((c) => (
              <ComponentCard key={c.key} component={c} weakest={c.key === score.weakest_component} />
            ))}
          </div>
          <p className="text-sm text-fg-secondary">
            Worked out with settings version {score.settings.version_no}.{" "}
            <Link className="text-fg-link underline" href="/health-score/settings">
              Change weights and bands
            </Link>
            {" · "}
            <Link className="text-fg-link underline" href="/health-score/history">
              See the history
            </Link>
          </p>
        </>
      ) : null}
    </div>
  );
}

async function NewView() {
  return <HealthScreen score={await serverGet<Score>("/health-score")} />;
}

export default async function HealthScorePage() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading your score" rows={4} />}>
        <NewView />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Financial health score</h1>
      <Suspense fallback={<Skeleton label="Loading your score" rows={4} />}>
        <View />
      </Suspense>
    </div>
  );
}
