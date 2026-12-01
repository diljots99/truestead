import type { Metadata } from "next";
import { Suspense } from "react";

import { TransfersPanel } from "@/components/accounts/TransfersPanel";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "Transfers" };

async function TransfersLoader() {
  const api = await serverApi();
  const [proposals, auto, linked, outside, entries, cats, people, me] = await Promise.all([
    api.GET("/transfer-proposals"),
    api.GET("/transfer-matches", { params: { query: { method: "auto", reviewed: false } } }),
    api.GET("/transfer-matches"),
    api.GET("/outside-transfers"),
    api.GET("/entries"),
    api.GET("/categories"),
    api.GET("/people", { params: { query: { active: true } } }),
    api.GET("/settings/accounts"),
  ]);
  if (!proposals.data || !auto.data || !linked.data || !outside.data || !cats.data) {
    return (
      <Alert tone="danger" title="Couldn't load your transfers">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const options = categoryOptions(cats.data).filter((c) => c.active);
  const pick = (kind: string) => options.filter((c) => c.kind === kind).map((c) => ({ id: c.id, name: c.name }));
  return (
    <TransfersPanel
      proposals={proposals.data.results ?? []}
      autoLinked={auto.data.results ?? []}
      linked={linked.data.results ?? []}
      outside={outside.data.results ?? []}
      entries={(entries.data?.results ?? []).map((e) => ({
        id: e.id ?? "",
        label: `${e.date ? displayDate(e.date) : ""} · ${e.plain_summary ?? e.description ?? "Entry"}`,
      }))}
      expenseCategories={pick("expense")}
      incomeCategories={pick("income")}
      people={(people.data?.results ?? []).map((p) => ({ id: p.id, name: p.display_name }))}
      canEdit={Boolean(people.data) && Boolean(me.data)}
    />
  );
}

export default function TransfersPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Transfers</h1>
      <p className="max-w-reading text-fg-secondary">
        Money moved between your own accounts is neither income nor spending. Confirm what we found, and say
        what the rest was.
      </p>
      <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
        <TransfersLoader />
      </Suspense>
    </div>
  );
}
