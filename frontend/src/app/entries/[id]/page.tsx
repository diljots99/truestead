import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Attachments, NoteEditor } from "@/components/Attachments";
import { AwaitingCounterpartBadge } from "@/components/ledger/EntryBadges";
import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Recategorise } from "@/components/ledger/Recategorise";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/Skeleton";
import { EntryDetail } from "@/components/ledger/EntryDetail";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { describe, displayMoment, linkLabel } from "@/lib/history";

export const metadata: Metadata = { title: "Entry" };

async function EntryView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (await newDesignOn()) return <EntryDetail id={id} />;
  const api = await serverApi();
  const [{ data: entry }, { data: audit }, { data: cats }] = await Promise.all([
    api.GET("/entries/{entryId}", { params: { path: { entryId: id } } }),
    api.GET("/entries/{entryId}/audit", { params: { path: { entryId: id } } }),
    api.GET("/categories"),
  ]);
  if (!entry) {
    return (
      <Alert tone="warning" title="Entry not found">
        It may belong to an account you can&apos;t see.
      </Alert>
    );
  }
  const links = entry.links ?? [];
  const settled = entry.kind === "reversal" || links.some((l) => l.link_type === "reversed_by");
  const posted = entry.state === "posted";
  const canCorrect = posted && !settled;
  const options = categoryOptions(cats ?? []);
  const allCategories = cats ?? [];
  const categoryName = (cid: string) => allCategories.find((c) => c.id === cid)?.name;
  const categoryKind = (cid: string | undefined) =>
    allCategories.find((c) => c.id === cid)?.kind ?? "expense";
  const tagged = (entry.lines ?? []).filter((line) => line.category);
  const canRecategorise = posted && !settled;
  const history = audit?.results ?? [];
  return (
    <article className="max-w-reading space-y-5">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <FactStatusBadge status={entry.state === "draft" ? null : entry.status} />
          <AwaitingCounterpartBadge awaiting={entry.awaiting_counterpart} />
          <span className="text-sm text-fg-muted">{entry.date ? displayDate(entry.date) : ""}</span>
        </div>
        <h1 className="font-serif text-3xl font-semibold">{entry.plain_summary}</h1>
        {entry.description ? <p className="text-fg-secondary">{entry.description}</p> : null}
        {entry.state === "draft" ? (
          <Alert tone="info" title="Draft">
            Not counted in any balance until it is posted.
          </Alert>
        ) : null}
        {settled ? (
          <Alert tone="info" title={entry.kind === "reversal" ? "This is a reversal" : "Corrected"}>
            {entry.kind === "reversal"
              ? "It cancels the entry it reverses, so neither counts."
              : "This entry was reversed and no longer counts. It stays here for the record."}
          </Alert>
        ) : null}
      </header>
      {canCorrect ? (
        <Link href={`/entries/${id}/correct`} className={`${BUTTON_SECONDARY} inline-flex items-center`}>
          Correct this entry
        </Link>
      ) : null}
      {links.length > 0 ? (
        <section aria-labelledby="links-heading" className="space-y-2">
          <h2 id="links-heading" className="text-lg font-semibold">
            Linked entries
          </h2>
          <ol className="space-y-1 border-l-2 border-line-subtle pl-4">
            {links.map((link) => (
              <li key={`${link.link_type}-${link.to_entry_id}`}>
                <span className="text-fg-secondary">{linkLabel(link.link_type)}: </span>
                <Link
                  href={`/entries/${link.to_entry_id}`}
                  className="text-fg-link underline hover:text-fg-link-hover"
                >
                  view entry
                </Link>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
      {canRecategorise
        ? tagged.map((line) => (
            <Recategorise
              key={line.line_no}
              entryId={id}
              lineNo={line.line_no ?? 0}
              currentId={line.category?.id ?? ""}
              kind={categoryKind(line.category?.id)}
              categories={options}
            />
          ))
        : null}
      <NoteEditor entryId={id} note={entry.note} />
      <Attachments entryId={id} attachments={entry.attachments ?? []} />
      {(entry.status_history ?? []).length > 1 ? (
        <section aria-labelledby="status-heading" className="space-y-2">
          <h2 id="status-heading" className="text-lg font-semibold">
            How sure we are
          </h2>
          <ol className="space-y-1 text-sm">
            {(entry.status_history ?? []).map((row) => (
              <li key={`${row.status}-${row.recorded_at}`} className="flex flex-wrap items-center gap-2">
                <FactStatusBadge status={row.status} />
                <span className="text-fg-secondary">{row.reason}</span>
                <span className="text-fg-muted">{row.recorded_at ? displayMoment(row.recorded_at) : ""}</span>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
      <details className="rounded-card border border-line-subtle bg-surface p-4">
        <summary className="cursor-pointer text-sm font-medium text-fg-link">Show journal lines</summary>
        <table className="mt-3 w-full text-sm">
          <caption className="sr-only">Journal lines</caption>
          <thead className="bg-surface-sunken text-left text-fg-secondary">
            <tr>
              <th scope="col" className="p-2 font-medium">
                Account
              </th>
              <th scope="col" className="p-2 font-medium">
                Category
              </th>
              <th scope="col" className="p-2 text-right font-medium">
                Debit
              </th>
              <th scope="col" className="p-2 text-right font-medium">
                Credit
              </th>
            </tr>
          </thead>
          <tbody>
            {(entry.lines ?? []).map((line) => (
              <tr key={line.line_no} className="border-t border-line-subtle">
                <td className="p-2">{line.account_label}</td>
                <td className="p-2 text-fg-secondary">{line.category?.name ?? ""}</td>
                <td className="p-2 text-right">{line.side === "D" ? <Money value={line.amount} /> : null}</td>
                <td className="p-2 text-right">{line.side === "C" ? <Money value={line.amount} /> : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <section aria-labelledby="history-heading" className="space-y-2">
        <h2 id="history-heading" className="text-lg font-semibold">
          History
        </h2>
        {history.length === 0 ? (
          <p className="text-sm text-fg-secondary">No history yet.</p>
        ) : (
          <ol className="space-y-2 text-sm">
            {history.map((row) => (
              <li key={row.sequence}>
                <span className="font-medium">{row.actor}</span> {describe(row, categoryName)}
                <span className="block text-fg-muted">
                  {row.recorded_at ? displayMoment(row.recorded_at) : ""}
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </article>
  );
}

export default function EntryPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the entry" />}>
      <EntryView params={params} />
    </Suspense>
  );
}
