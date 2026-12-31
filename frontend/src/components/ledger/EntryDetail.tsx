import type { ReactNode } from "react";

import { Attachments, NoteEditor } from "@/components/Attachments";
import { EntryScreen } from "@/components/ledger/EntryScreen";
import { Recategorise } from "@/components/ledger/Recategorise";
import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { ProtoTable, SectionCard } from "@/components/ui/Page";
import { serverApi, serverGet } from "@/lib/bff";
import { categoryOptions, uncategorisedIds } from "@/lib/categories";
import { describe, displayMoment, linkLabel } from "@/lib/history";
import Link from "next/link";

/** The new design's one-transaction screen (specs/026): the prototype's txDetail with real data. */
export async function EntryDetail({ id }: { id: string }) {
  const api = await serverApi();
  const [{ data: entry }, { data: audit }, { data: cats }, { data: periods }, payee] = await Promise.all([
    api.GET("/entries/{entryId}", { params: { path: { entryId: id } } }),
    api.GET("/entries/{entryId}/audit", { params: { path: { entryId: id } } }),
    api.GET("/categories"),
    api.GET("/periods"),
    serverGet<{ payee_name: string | null }>(`/entries/${id}/payee`),
  ]);
  if (!entry) {
    return (
      <Alert tone="warning" title="Transaction not found">
        It may belong to an account you can&apos;t see.{" "}
        <Link href="/transactions" className="underline">
          Back to transactions
        </Link>
      </Alert>
    );
  }
  const lines = entry.lines ?? [];
  const links = entry.links ?? [];
  const settled = entry.kind === "reversal" || links.some((l) => l.link_type === "reversed_by");
  const posted = entry.state === "posted";
  const categoryLines = lines.filter((l) => l.category);
  const money = lines.find((l) => !l.category) ?? lines[0];
  const single = categoryLines.length === 1 ? categoryLines[0] : null;
  const allCategories = cats ?? [];
  const categoryName = (cid: string) => allCategories.find((c) => c.id === cid)?.name;
  const real = single?.category && single.category.tag_version ? single.category : null;
  const history = audit?.results ?? [];
  const statuses = entry.status_history ?? [];
  const options = categoryOptions(allCategories);
  const extras: ReactNode = (
    <>
      {categoryLines.length > 1 && posted && !settled
        ? categoryLines.map((line) => (
            <Recategorise
              key={line.line_no}
              entryId={id}
              lineNo={line.line_no ?? 0}
              currentId={line.category?.id ?? ""}
              kind={allCategories.find((c) => c.id === line.category?.id)?.kind ?? "expense"}
              categories={options}
            />
          ))
        : null}
      {links.length > 0 ? (
        <SectionCard title="Linked entries">
          <ol className="space-y-1">
            {links.map((link) => (
              <li key={`${link.link_type}-${link.to_entry_id}`}>
                <span className="text-fg-secondary">{linkLabel(link.link_type)}: </span>
                <Link href={`/entries/${link.to_entry_id}`} className="text-fg-link underline">
                  view entry
                </Link>
              </li>
            ))}
          </ol>
        </SectionCard>
      ) : null}
      <SectionCard title="Notes and papers">
        <NoteEditor entryId={id} note={entry.note} />
        <Attachments entryId={id} attachments={entry.attachments ?? []} />
      </SectionCard>
      <details className="rounded-card border border-line-subtle bg-surface p-4">
        <summary className="cursor-pointer text-sm font-medium text-fg-link">Show journal lines</summary>
        <ProtoTable
          caption="Journal lines"
          columns={[{ h: "Account" }, { h: "Category" }, { h: "Debit", num: true }, { h: "Credit", num: true }]}
          rows={lines.map((l) => [
            l.account_label,
            l.category?.name ?? "",
            l.side === "D" ? <Money key="d" value={l.amount} /> : null,
            l.side === "C" ? <Money key="c" value={l.amount} /> : null,
          ])}
        />
      </details>
      <SectionCard title="History">
        {history.length === 0 ? (
          <p className="text-sm text-fg-secondary">No history yet.</p>
        ) : (
          <ol className="space-y-2 text-sm">
            {history.map((row) => (
              <li key={row.sequence}>
                <span className="font-medium">{row.actor}</span> {describe(row, categoryName)}
                <span className="block text-fg-muted">{row.recorded_at ? displayMoment(row.recorded_at) : ""}</span>
              </li>
            ))}
          </ol>
        )}
        {statuses.length > 1 ? (
          <ol aria-label="How sure we are" className="space-y-1 text-sm">
            {statuses.map((row) => (
              <li key={`${row.status}-${row.recorded_at}`} className="flex flex-wrap items-center gap-2">
                <FactStatusBadge status={row.status} />
                <span className="text-fg-secondary">{row.reason}</span>
              </li>
            ))}
          </ol>
        ) : null}
      </SectionCard>
    </>
  );
  const flow = entry.kind === "income" ? "in" : entry.kind === "expense" ? "out" : undefined;
  const month = (entry.date ?? "").slice(0, 7);
  return (
    <EntryScreen
      entry={{
        id,
        kind: entry.kind ?? "journal",
        date: entry.date ?? "",
        title: entry.description || entry.plain_summary || "Entry",
        description: entry.description ?? "",
        amount: money?.amount ?? null,
        flow,
        accountName: money?.account_label ?? "",
        accountId: money?.account_id ?? "",
        lineNo: single?.line_no ?? null,
        categoryId: real?.id ?? "",
        categoryName: categoryLines.length > 1 ? "Split across categories" : (real?.name ?? ""),
        payeeName: payee?.payee_name ?? null,
        corrected: Boolean(entry.reverses_entry_id || entry.correction_group_id),
        draft: !posted,
        settled,
        locked: (periods ?? []).some((p) => p.month === month && p.state === "locked"),
      }}
      categories={options}
      uncategorised={uncategorisedIds(allCategories)}
    >
      {extras}
    </EntryScreen>
  );
}
