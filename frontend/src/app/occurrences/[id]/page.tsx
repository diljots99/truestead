import type { Metadata } from "next";
import { Suspense } from "react";

import { OccurrenceDetail } from "@/components/obligations/OccurrenceDetail";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { OccurrenceDetailView } from "@/lib/obligations";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Bill" };

async function Loader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const occurrence = await obligationsGet<OccurrenceDetailView>(`/occurrences/${id}`);
  if (!occurrence) {
    return (
      <Alert tone="warning" title="Bill not found">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  const accounts = await obligationsGet<{ items: { id: string; nickname: string }[] }>("/financial-accounts");
  return (
    <OccurrenceDetail
      occurrence={occurrence}
      newDesign={await newDesignOn()}
      accounts={(accounts?.items ?? []).map((a) => ({ id: a.id, name: a.nickname }))}
    />
  );
}

export default function OccurrencePage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the bill" rows={4} />}>
      <Loader params={params} />
    </Suspense>
  );
}
