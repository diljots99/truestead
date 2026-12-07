import type { Metadata } from "next";
import { Suspense } from "react";

import { SuggestionCard } from "@/components/credit/SuggestionCard";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { SuggestionRow } from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";

export const metadata: Metadata = { title: "Suggestions" };

async function View() {
  const data = await creditGet<{ items: SuggestionRow[] }>("/suggestions");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your suggestions">
        Try again in a moment.
      </Alert>
    );
  }
  if (data.items.length === 0) {
    return <p className="text-fg-secondary">No suggestions right now.</p>;
  }
  return (
    <ul className="space-y-3">
      {data.items.map((s) => (
        <SuggestionCard key={s.id} suggestion={s} />
      ))}
    </ul>
  );
}

export default function Page() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Suggestions</h1>
      <p className="max-w-reading text-fg-secondary">
        Suggestions come from fixed rules over your own reports. They do not predict a score and never name a
        product.
      </p>
      <Suspense fallback={<Skeleton label="Loading suggestions" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
