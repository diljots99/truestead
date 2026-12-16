import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ColumnCheckForm } from "@/components/imports/ColumnCheckForm";
import { ColumnMapper } from "@/components/imports/ColumnMapper";
import { GateResultPanel } from "@/components/imports/GateResultPanel";
import { ImportActions } from "@/components/imports/ImportActions";
import { ImportStatusBadge } from "@/components/imports/ImportStatusBadge";
import { ReviewReasonCard } from "@/components/imports/ReviewReasonCard";
import { ReviewSplitView } from "@/components/imports/ReviewSplitView";
import { Money } from "@/components/Money";
import { BackLink, PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { shortDate } from "@/lib/imports";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Statement" };

async function Detail({ params, newDesign = false }: { params: Promise<{ id: string }>; newDesign?: boolean }) {
  const { id } = await params;
  const api = await serverApi();
  const detail = await api.GET("/imports/{importId}", { params: { path: { importId: id } } });
  if (!detail.data) notFound();
  const d = detail.data;
  const needsMapping = d.review.some((r) => r.reason === "format_unrecognised");
  const [lines, matches, mapping] = await Promise.all([
    d.statement ? api.GET("/imports/{importId}/lines", { params: { path: { importId: id }, query: {} } }) : null,
    api.GET("/imports/{importId}/matches", { params: { path: { importId: id } } }),
    needsMapping ? api.GET("/imports/{importId}/mapping", { params: { path: { importId: id } } }) : null,
  ]);
  const isSheet = Boolean(mapping?.data && (mapping.data.header_row ?? []).length > 0);
  return (
    <div className="space-y-6">
      {newDesign && (
        <>
          <BackLink href="/imports">← Imports</BackLink>
          {needsMapping ? (
            <PageHeader
              title="Read a new file"
              description="Tell Truestead how to read an unfamiliar file: columns, dates, amounts and balances."
            />
          ) : (
            <PageHeader title="Statement" description="What was read, whether it adds up and what is still needed." />
          )}
        </>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <ImportStatusBadge state={d.state} />
        <span className="text-fg-secondary">
          {shortDate(d.period_start)} to {shortDate(d.period_end)}
          {d.reader ? ` · read with ${d.reader}` : ""}
        </span>
      </div>
      {d.statement && (
        <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
          <div className="flex justify-between gap-3"><dt>Opening balance</dt><dd><Money value={d.statement.opening_balance} /></dd></div>
          <div className="flex justify-between gap-3"><dt>Closing balance</dt><dd><Money value={d.statement.closing_balance} /></dd></div>
          {d.statement.statement_type === "credit_card" && (
            <>
              <div className="flex justify-between gap-3"><dt>Previous balance</dt><dd><Money value={d.statement.previous_balance} /></dd></div>
              <div className="flex justify-between gap-3"><dt>Amount due</dt><dd><Money value={d.statement.total_amount_due} /></dd></div>
            </>
          )}
        </dl>
      )}
      <GateResultPanel gate={d.gate} />
      {d.error && <p role="alert" className="text-sm text-danger-fg">{d.error}</p>}
      <ImportActions importId={id} state={d.state} />
      {d.review.length > 0 && (
        <section aria-labelledby="needs-title" className="space-y-3">
          <h2 id="needs-title" className="text-lg font-semibold">What is needed</h2>
          {d.review.map((item) => (
            <ReviewReasonCard key={item.reason} item={item} importId={id} candidates={d.candidate_accounts ?? []} isSheet={isSheet} />
          ))}
        </section>
      )}
      {needsMapping && mapping?.data && isSheet && !newDesign && (
        <ColumnMapper importId={id} header={mapping.data.header_row ?? []} rows={mapping.data.rows ?? []} />
      )}
      {needsMapping && mapping?.data && isSheet && newDesign && (
        <ColumnCheckForm importId={id} header={mapping.data.header_row ?? []} rows={mapping.data.rows ?? []} />
      )}
      {lines?.data && (
        <ReviewSplitView
          importId={id}
          documentId={d.document_id}
          lines={lines.data.results ?? []}
          matches={(matches.data ?? []) as never}
          posted={d.state === "posted"}
          breakOrdinal={d.gate.break_ordinal}
        />
      )}
    </div>
  );
}

async function Body({ params }: { params: Promise<{ id: string }> }) {
  const newDesign = await newDesignOn();
  const detail = (
    <Suspense fallback={<Skeleton label="Loading the statement" rows={6} />}>
      <Detail params={params} newDesign={newDesign} />
    </Suspense>
  );
  if (newDesign) return detail;
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Statement</h1>
      {detail}
    </div>
  );
}

export default function ImportPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the statement" rows={6} />}>
      <Body params={params} />
    </Suspense>
  );
}
