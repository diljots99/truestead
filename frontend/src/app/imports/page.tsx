import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ImportStatusBadge } from "@/components/imports/ImportStatusBadge";
import { ImportsScreen } from "@/components/imports/ImportsScreen";
import { MonthOverview } from "@/components/imports/MonthOverview";
import { PostedToday } from "@/components/imports/PostedToday";
import { UploadStatements } from "@/components/imports/UploadStatements";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { monthOf, REASON_WORDS, shortDate } from "@/lib/imports";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Statements" };

async function Overview({ newDesign = false }: { newDesign?: boolean }) {
  const api = await serverApi();
  const month = monthOf(new Date());
  const [overview, queue, today, recent] = await Promise.all([
    api.GET("/imports/overview", { params: { query: { month } } }),
    api.GET("/imports/review-queue"),
    api.GET("/imports/posted-today"),
    api.GET("/imports"),
  ]);
  if (!overview.data && !recent.data) {
    return <Alert tone="danger" title="Statements couldn't be loaded" live>Try again in a moment.</Alert>;
  }
  const waiting = queue.data?.results ?? [];
  if (newDesign) {
    const accounts = await api.GET("/financial-accounts", { params: { query: { basis: "responsibility" } } });
    const names = Object.fromEntries(
      (accounts.data?.results ?? []).map((a) => [a.id, a.last4 ? `${a.nickname} ··${a.last4}` : a.nickname]),
    );
    return (
      <ImportsScreen
        waiting={waiting}
        recent={recent.data?.results ?? []}
        today={today.data ?? []}
        overview={overview.data?.accounts ?? []}
        accounts={names}
      />
    );
  }
  return (
    <div className="space-y-8">
      {waiting.length > 0 && (
        <section aria-labelledby="queue-title" className="space-y-2">
          <h2 id="queue-title" className="text-lg font-semibold">
            Waiting for you
          </h2>
          <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
            {waiting.map((item) => (
              <li key={`${item.import_id}-${item.reason}`} className="flex flex-wrap items-center gap-3 p-3 text-sm">
                <span className="font-medium">{REASON_WORDS[item.reason] ?? item.reason}</span>
                <span className="flex-1 text-fg-secondary">{item.action}</span>
                <Link className="underline" href={`/imports/${item.import_id}`}>
                  Review
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <PostedToday rows={today.data ?? []} />
      {overview.data && <MonthOverview month={month} rows={overview.data.accounts ?? []} />}
      <section aria-labelledby="recent-title" className="space-y-2">
        <h2 id="recent-title" className="text-lg font-semibold">
          Recent imports
        </h2>
        <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
          {(recent.data?.results ?? []).map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <Link className="flex-1 underline" href={`/imports/${r.id}`}>
                {r.institution_code ?? "Statement"}, {shortDate(r.period_start)} to {shortDate(r.period_end)}
              </Link>
              <ImportStatusBadge state={r.state} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

async function Body() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Imports"
          description="Statements waiting for you and recent imports. Nothing is posted until its checks pass."
        />
        <Suspense fallback={<Skeleton label="Loading statements" rows={5} />}>
          <Overview newDesign />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Statements</h1>
        <p className="max-w-reading text-fg-secondary">
          Statements are read, checked against their own balances, and posted only when they add up.
        </p>
      </div>
      <UploadStatements />
      <Suspense fallback={<Skeleton label="Loading statements" rows={5} />}>
        <Overview />
      </Suspense>
    </div>
  );
}

export default function ImportsPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading statements" rows={5} />}>
      <Body />
    </Suspense>
  );
}
