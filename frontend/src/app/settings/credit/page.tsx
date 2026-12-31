import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { KeyValue, NotAvailableYet, PageHeader, ProtoCard } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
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
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <ProtoCard title="Credit report reminders and checks">
          <KeyValue
            rows={[
              ["Utilisation to flag", `${Math.round(Number(s.utilisation_threshold) * 100)}%`],
              ["Days before a closed record counts as late to update", String(s.closed_open_delay_days)],
              ["Days between dispute reviews", String(s.dispute_review_interval_days)],
              ["Kinds of record bureaus do not carry", s.non_reporting_kinds.join(", ").replaceAll("_", " ") || "None"],
            ]}
          />
        </ProtoCard>
        <NotAvailableYet>Changing these values here is not available yet. A reminder to add a report on a schedule is not stored.</NotAvailableYet>
      </div>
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

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Credit" />
        <Suspense fallback={<Skeleton label="Loading settings" rows={3} />}>
          <View />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Credit settings</h1>
      <Suspense fallback={<Skeleton label="Loading settings" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
