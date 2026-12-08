import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { creditGet } from "@/lib/creditApi";

export const metadata: Metadata = { title: "Credit settings" };

interface Settings {
  utilisation_threshold: string;
  closed_open_delay_days: number;
  dispute_review_interval_days: number;
  non_reporting_kinds: string[];
}

async function View() {
  const s = await creditGet<Settings>("/settings");
  if (!s) {
    return (
      <Alert tone="danger" title="Couldn't load credit settings">
        Only the household owner can see these. Try again in a moment.
      </Alert>
    );
  }
  return (
    <dl className="grid gap-2 text-sm sm:grid-cols-2">
      <div>
        <dt className="text-fg-secondary">Utilisation to flag</dt>
        <dd>{Math.round(Number(s.utilisation_threshold) * 100)}%</dd>
      </div>
      <div>
        <dt className="text-fg-secondary">Days before a closed record counts as late to update</dt>
        <dd>{s.closed_open_delay_days}</dd>
      </div>
      <div>
        <dt className="text-fg-secondary">Days between dispute reviews</dt>
        <dd>{s.dispute_review_interval_days}</dd>
      </div>
      <div>
        <dt className="text-fg-secondary">Kinds of record bureaus do not carry</dt>
        <dd>{s.non_reporting_kinds.join(", ").replaceAll("_", " ") || "None"}</dd>
      </div>
    </dl>
  );
}

export default function Page() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Credit settings</h1>
      <Suspense fallback={<Skeleton label="Loading settings" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
