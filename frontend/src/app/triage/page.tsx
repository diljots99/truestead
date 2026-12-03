import type { Metadata } from "next";
import { Suspense } from "react";

import { TriageQueue } from "@/components/triage/TriageQueue";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { TriageItem } from "@/lib/f05";
import { LoadFailed, loadChoices } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Categorise" };

async function Queue() {
  const [summary, items, choices] = await Promise.all([
    serverGet<{ count: number; total: string }>("/triage/summary"),
    serverGet<{ results: TriageItem[] }>("/triage/items?limit=50"),
    loadChoices(),
  ]);
  if (!summary || !items || !choices) return <LoadFailed what="your review queue" />;
  return <TriageQueue items={items.results} total={summary.total} categories={choices} />;
}

export default function TriagePage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Categorise</h1>
      <p className="max-w-reading text-fg-secondary">
        Decide one line at a time. Enter accepts a suggestion; S skips; T hands a line to transfer matching.
      </p>
      <Suspense fallback={<Skeleton label="Loading your review queue" />}>
        <Queue />
      </Suspense>
    </div>
  );
}
