import type { Metadata } from "next";
import { Suspense } from "react";

import { AlertsList, type BudgetAlertView } from "@/components/alerts/AlertsList";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Alerts" };

async function Alerts() {
  const list = await serverGet<{ results: BudgetAlertView[] }>("/budget-alerts");
  if (!list) return <LoadFailed what="your alerts" />;
  return <AlertsList initial={list.results} />;
}

export default function AlertsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Alerts</h1>
      <p className="max-w-reading text-fg-secondary">Budget alerts. Unusual-spending alerts are under Insights.</p>
      <Suspense fallback={<Skeleton label="Loading your alerts" />}>
        <Alerts />
      </Suspense>
    </div>
  );
}
