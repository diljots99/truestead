import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { CoverageState } from "@/components/accounts/CoverageMap";
import { TransfersPanel } from "@/components/accounts/TransfersPanel";
import { MissingStatements } from "@/components/triage/MissingStatements";
import { TransferCards } from "@/components/triage/TransferCards";
import { TransfersScreen } from "@/components/triage/TransfersScreen";
import { ReviewPane } from "@/components/triage/ReviewPane";
import { BulkCategorise, type ReviewRow } from "@/components/ledger/BulkCategorise";
import { TriageQueue } from "@/components/triage/TriageQueue";
import { Alert } from "@/components/ui/Alert";
import { serverApi, serverGet } from "@/lib/bff";
import { categoryOptions, uncategorisedIds } from "@/lib/categories";
import { monthLabel } from "@/lib/coverage";
import { displayDate } from "@/lib/dates";
import type { TriageItem } from "@/lib/f05";
import { LoadFailed, loadChoices } from "@/lib/f05-server";

/** The loaders of the four review screens, shared by their own pages and the merged To review page. */

export async function UncategorisedList({ withUndo = false }: { withUndo?: boolean } = {}) {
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
        // UX-009 (new design): the narration, because the amount already has its own column
        summary: (withUndo ? entry.description : undefined) || (entry.plain_summary ?? ""),
        ...(withUndo && entry.description ? { description: entry.description } : {}),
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
  const back = withUndo ? uncategorisedIds(cats.data) : undefined;
  if (back) {
    const payees = await serverGet<{ results: { id: string; name: string }[] }>("/payees");
    return (
      <ReviewPane
        payees={payees?.results.map((p) => ({ id: p.id, name: p.name }))}
        rows={rows}
        categories={categoryOptions(cats.data)}
        uncategorised={back}
      />
    );
  }
  return (
    <BulkCategorise
      rows={rows}
      categories={categoryOptions(cats.data)}
      uncategorised={withUndo ? uncategorisedIds(cats.data) : undefined}
    />
  );
}

export async function TriageLoader() {
  const [summary, items, choices] = await Promise.all([
    serverGet<{ count: number; total: string }>("/triage/summary"),
    serverGet<{ results: TriageItem[] }>("/triage/items?limit=50"),
    loadChoices(),
  ]);
  if (!summary || !items || !choices) return <LoadFailed what="your review queue" />;
  return <TriageQueue items={items.results} total={summary.total} categories={choices} />;
}

/** `cards` is the new design's "To confirm" layout; without it the full transfers panel shows. */
export async function TransfersLoader({ cards = false, table = false }: { cards?: boolean; table?: boolean } = {}) {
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
  if (cards) {
    return <TransferCards proposals={proposals.data.results ?? []} canEdit={Boolean(people.data) && Boolean(me.data)} />;
  }
  const options = categoryOptions(cats.data).filter((c) => c.active);
  const pick = (kind: string) => options.filter((c) => c.kind === kind).map((c) => ({ id: c.id, name: c.name }));
  if (table) {
    return (
      <TransfersScreen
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

export async function GapList({
  searchParams,
  cards = false,
}: {
  searchParams: Promise<{ cursor?: string }>;
  cards?: boolean;
}) {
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
  if (cards) return <MissingStatements gaps={rows} next={data.next_cursor} />;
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
            <span>
              <Link href={`/accounts/${r.account.id}`} className="underline">
                {r.account.nickname}
              </Link>
              {r.account.last4 ? <>{" "}<MaskedNumber accountId={r.account.id} last4={r.account.last4} compact /></> : null}
            </span>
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
