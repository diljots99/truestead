import type { Metadata } from "next";
import { Suspense } from "react";

import { RemindersPage } from "@/app/alerts/RemindersPage";
import { DeliveryHistory } from "@/components/obligations/DeliveryHistory";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import type { DeliveryRow } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "What was sent" };

async function Loader() {
  const data = await obligationsGet<{ items: DeliveryRow[] }>("/me/delivery-history");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load what was sent">
        Try again in a moment.
      </Alert>
    );
  }
  return <DeliveryHistory rows={data.items} />;
}

export default async function DeliveryHistoryPage() {
  if (await newDesignOn()) return <RemindersPage />;
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">What was sent</h1>
      <Suspense fallback={<Skeleton label="Loading what was sent" rows={4} />}>
        <Loader />
      </Suspense>
    </div>
  );
}
