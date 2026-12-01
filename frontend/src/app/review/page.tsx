import type { Metadata } from "next";
import { Suspense } from "react";

import { BulkCategorise, type ReviewRow } from "@/components/ledger/BulkCategorise";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";

export const metadata: Metadata = { title: "Review" };

async function UncategorisedList() {
  const api = await serverApi();
  const [list, cats] = await Promise.all([
    api.GET("/entries", { params: { query: { uncategorised: true } } }),
    api.GET("/categories"),
  ]);
  if (!list.data || !cats.data) {
    return (
      <Alert tone="danger" title="Couldn't load the review list">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const rows: ReviewRow[] = (list.data.results ?? []).flatMap((entry) =>
    (entry.lines ?? [])
      .filter((line) => line.category && line.category.tag_version === 0)
      .map((line) => ({
        entryId: entry.id ?? "",
        lineNo: line.line_no ?? 0,
        summary: entry.plain_summary ?? "",
        date: entry.date ?? "",
        kind: entry.kind === "income" ? ("income" as const) : ("expense" as const),
        amount: line.amount,
      })),
  );
  if (rows.length === 0) {
    return (
      <div className="rounded-card border border-line-subtle bg-surface p-6">
        <h2 className="text-xl font-semibold">All caught up</h2>
        <p className="text-fg-secondary">Nothing to categorise.</p>
      </div>
    );
  }
  return <BulkCategorise rows={rows} categories={categoryOptions(cats.data)} />;
}

export default function ReviewPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">To categorise</h1>
      <p className="max-w-reading text-fg-secondary">
        These are counted in your totals as Uncategorised until you pick a category.
      </p>
      <Suspense fallback={<Skeleton label="Loading entries to categorise" />}>
        <UncategorisedList />
      </Suspense>
    </div>
  );
}
