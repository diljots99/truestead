import type { Metadata } from "next";
import { Suspense } from "react";

import { ClaimTimeline } from "@/components/insurance/ClaimTimeline";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { ClaimRow } from "@/lib/insurance";
import { insuranceGet } from "@/lib/insuranceApi";

export const metadata: Metadata = { title: "Claims" };

async function View() {
  const data = await insuranceGet<{ items: ClaimRow[] }>("/claims");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your claims">
        Try again in a moment.
      </Alert>
    );
  }
  return <ClaimTimeline claims={data.items} />;
}

export default function Page() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Claims</h1>
      <Suspense fallback={<Skeleton label="Loading claims" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
