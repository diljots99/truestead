import type { Metadata } from "next";
import { Suspense } from "react";

import { PeriodsManager } from "@/components/ledger/PeriodsManager";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Month locking" };

async function PeriodsLoader() {
  const api = await serverApi();
  const [setting, periods] = await Promise.all([api.GET("/settings/period-locking"), api.GET("/periods")]);
  if (!setting.data || !periods.data) {
    return <Alert tone="warning" title="Only the household owner can manage month locking" />;
  }
  return <PeriodsManager enabled={Boolean(setting.data.enabled)} periods={periods.data} proto={await newDesignOn()} />;
}

export default async function PeriodsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Month locking" />
        <Suspense fallback={<Skeleton label="Loading months" rows={5} />}>
          <PeriodsLoader />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Month locking</h1>
      <Suspense fallback={<Skeleton label="Loading months" rows={5} />}>
        <PeriodsLoader />
      </Suspense>
    </div>
  );
}
