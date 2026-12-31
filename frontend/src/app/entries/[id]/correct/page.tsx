import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { CorrectionForm } from "@/components/ledger/CorrectionForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { EntryDetail } from "@/components/ledger/EntryDetail";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Correct an entry" };

async function CorrectLoader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (await newDesignOn()) return <EntryDetail id={id} />;
  const api = await serverApi();
  const [entry, accounts, categories] = await Promise.all([
    api.GET("/entries/{entryId}", { params: { path: { entryId: id } } }),
    api.GET("/ledger-accounts"),
    api.GET("/categories"),
  ]);
  if (!entry.data || !accounts.data || !categories.data) {
    return (
      <Alert tone="warning" title="Entry not found">
        It may belong to an account you can&apos;t see.
      </Alert>
    );
  }
  const e = entry.data;
  const links = e.links ?? [];
  const settled = e.kind === "reversal" || links.some((l) => l.link_type === "reversed_by");
  if (e.state !== "posted" || settled) {
    return (
      <Alert tone="info" title="Nothing to correct here">
        {e.state !== "posted"
          ? "Drafts aren't corrected: open the draft and edit it."
          : "This entry is already part of a correction."}{" "}
        <Link href={`/entries/${id}`} className="text-fg-link underline">
          Back to the entry
        </Link>
      </Alert>
    );
  }
  const lines = e.lines ?? [];
  const money = lines.find((l) => l.category === null) ?? lines[0];
  const spent = lines.find((l) => l.category) ?? lines[0];
  const today = await requestToday();
  return (
    <CorrectionForm
      entry={{
        id,
        kind: e.kind ?? "journal",
        date: e.date ?? today,
        description: e.description ?? "",
        amount: money?.amount?.amount ?? "",
        accountId: money?.account_id ?? "",
        categoryId: spent?.category && spent.category.tag_version ? (spent.category.id ?? "") : "",
      }}
      accounts={(accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }))}
      categories={categoryOptions(categories.data)}
      today={today}
    />
  );
}

async function Body({ params }: { params: Promise<{ id: string }> }) {
  const loader = (
    <Suspense fallback={<Skeleton label="Loading the entry" rows={5} />}>
      <CorrectLoader params={params} />
    </Suspense>
  );
  if (await newDesignOn()) return loader;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Correct this entry</h1>
        <p className="max-w-reading text-fg-secondary">
          Recorded entries are never edited. The wrong entry is reversed, so it stops counting, and both stay
          in the history.
        </p>
      </div>
      {loader}
    </div>
  );
}

export default function CorrectPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the entry" rows={5} />}>
      <Body params={params} />
    </Suspense>
  );
}
