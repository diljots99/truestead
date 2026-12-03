import type { Metadata } from "next";
import { Suspense } from "react";

import { RecurringProposals, type RecurringProposalView } from "@/components/insights/RecurringProposals";
import { type InsightSettingsView, SpendingAlerts, type SpendingAlertView } from "@/components/insights/SpendingAlerts";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Insights" };

async function Insights() {
  const [recurring, alerts, settings] = await Promise.all([
    serverGet<{ results: RecurringProposalView[] }>("/recurring-proposals"),
    serverGet<{ results: SpendingAlertView[] }>("/spending-alerts"),
    serverGet<InsightSettingsView>("/insights/settings"),
  ]);
  if (!recurring || !alerts || !settings) return <LoadFailed what="your insights" />;
  return (
    <Tabs
      label="Insights"
      tabs={[
        { id: "recurring", label: "Recurring", count: recurring.results.length },
        { id: "unusual", label: "Unusual spending", count: alerts.results.length },
      ]}
      render={(id) =>
        id === "recurring" ? (
          <RecurringProposals initial={recurring.results} />
        ) : (
          <SpendingAlerts initial={alerts.results} settings={settings} />
        )
      }
    />
  );
}

export default function InsightsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Insights</h1>
      <Suspense fallback={<Skeleton label="Loading your insights" />}>
        <Insights />
      </Suspense>
    </div>
  );
}
