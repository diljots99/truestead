import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ReconcilePanel } from "@/components/accounts/ReconcilePanel";
import { StatementReconcile } from "@/components/accounts/StatementReconcile";
import { BackLink, PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { displayDate } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Reconcile a statement" };

/** A statement's lines come in pages; 20 pages is far more than one month of one account. */
const MAX_PAGES = 20;

type Params = Promise<{ id: string; statementId: string }>;

async function Body({ params }: { params: Params }) {
  const { id, statementId } = await params;
  const api = await serverApi();
  const { data: statement } = await api.GET("/statements/{statementId}", { params: { path: { statementId } } });
  if (!statement || statement.account_id !== id) notFound();
  const lines = [];
  let cursor: string | undefined;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const { data } = await api.GET("/statements/{statementId}/lines", {
      params: { path: { statementId }, query: cursor ? { cursor } : {} },
    });
    if (!data) notFound();
    lines.push(...(data.results ?? []));
    cursor = data.next_cursor ?? undefined;
    if (!cursor) break;
  }
  const today = await requestToday();
  const period = `${displayDate(statement.period_start)} to ${displayDate(statement.period_end)}`;
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <BackLink href={`/accounts/${id}`}>← Account</BackLink>
        <PageHeader
          title="Reconcile"
          description={`${period}. Tick each line against the statement, explain differences, then reconcile. A reconciled period can be reopened with a reason.`}
        />
        <StatementReconcile statement={statement} lines={lines} today={today} />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Reconcile a statement</h1>
      <p className="max-w-reading text-fg-secondary">{period}</p>
      <ReconcilePanel statement={statement} lines={lines} accountId={id} today={today} />
    </div>
  );
}

export default function StatementPage({ params }: { params: Params }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the statement" rows={6} />}>
      <Body params={params} />
    </Suspense>
  );
}
