import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { CoverageState } from "@/components/accounts/CoverageMap";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { monthLabel } from "@/lib/coverage";

export const metadata: Metadata = { title: "Missing statements" };

async function GapList({ searchParams }: { searchParams: Promise<{ cursor?: string }> }) {
  const { cursor } = await searchParams;
  const api = await serverApi();
  const { data } = await api.GET("/coverage", { params: { query: cursor ? { cursor } : {} } });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load the missing statements">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const rows = data.results ?? [];
  if (rows.length === 0) {
    return (
      <div className="rounded-card border border-line-subtle bg-surface p-6">
        <h2 className="text-xl font-semibold">Nothing missing</h2>
        <p className="text-fg-secondary">Every month that needs a statement has one.</p>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {rows.map((r) => (
          <li key={`${r.account.id}-${r.month}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 p-3">
            <span className="w-24 font-medium">{monthLabel(r.month)}</span>
            <Link href={`/accounts/${r.account.id}`} className="underline">
              {r.account.nickname}
              {r.account.last4 ? ` ••${r.account.last4}` : ""}
            </Link>
            <CoverageState state={r.state} />
          </li>
        ))}
      </ul>
      {data.next_cursor ? (
        <Link href={`/coverage?cursor=${data.next_cursor}`} className="underline">
          Show more
        </Link>
      ) : null}
    </div>
  );
}

export default function CoveragePage({ searchParams }: { searchParams: Promise<{ cursor?: string }> }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Missing statements</h1>
      <p className="max-w-reading text-fg-secondary">
        Months that still need a statement, a reconciliation or a fix, oldest first.
      </p>
      <Suspense fallback={<Skeleton label="Loading the missing statements" rows={5} />}>
        <GapList searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
