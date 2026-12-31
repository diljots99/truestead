import type { Metadata } from "next";
import { Suspense } from "react";

import { CoverageSummary } from "@/components/insurance/CoverageSummary";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CoverageData } from "@/lib/insurance";
import { insuranceGet } from "@/lib/insuranceApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CoverScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Cover" };

async function View() {
  const data = await insuranceGet<CoverageData>("/coverage");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your cover">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <CoverScreen data={data} />;
  return <CoverageSummary data={data} />;
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading cover" rows={5} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Who is covered</h1>
      <p className="max-w-reading text-fg-secondary">
        Facts from the policies you recorded. This is not advice on how much cover you need.
      </p>
      <Suspense fallback={<Skeleton label="Loading cover" rows={5} />}>
        <View />
      </Suspense>
    </div>
  );
}
