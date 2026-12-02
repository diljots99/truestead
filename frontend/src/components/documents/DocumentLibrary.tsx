"use client";

import { FileText, Lock, Search, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ExtractionStatusBadge } from "@/components/documents/ExtractionStatusBadge";
import { SearchSnippet } from "@/components/documents/SearchSnippet";
import { UploadDropzone } from "@/components/documents/UploadDropzone";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import type { components } from "@/lib/api/schema";
import { documentDate, fileSize, TYPE_LABEL_FALLBACK } from "@/lib/documents";

type Summary = components["schemas"]["DocumentSummary"];
type DocType = components["schemas"]["DocumentType"];
type Health = components["schemas"]["VaultHealth"];

export interface LibraryParams {
  q?: string;
  doc_type?: string;
  tag?: string;
  needs_details?: string;
  is_locked?: string;
  is_sensitive?: string;
  include_superseded?: string;
  cursor?: string;
}

function nextHref(params: LibraryParams, cursor: string): string {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...params, cursor })) if (value) q.set(key, value);
  return `/documents?${q.toString()}`;
}

/**
 * The library: add files, search, filter, and see what still needs details (F09 US1, US3).
 * The list is rendered on the server from the URL, so a search is just a link you can share.
 */
export function DocumentLibrary({
  rows,
  next,
  types,
  alerts,
  params,
  canAdd = true,
  failed = false,
}: {
  rows: Summary[];
  next: string | null;
  types: DocType[];
  alerts: NonNullable<Health["alerts"]>;
  params: LibraryParams;
  canAdd?: boolean;
  failed?: boolean;
}) {
  const router = useRouter();
  const filtered = Object.entries(params).some(([k, v]) => k !== "cursor" && v);
  const check = (name: keyof LibraryParams) => params[name] === "true";
  return (
    <div className="space-y-6">
      {alerts.length > 0 ? (
        <Alert tone="danger" title="The vault needs attention" live>
          <ul className="list-disc ps-5">
            {alerts.map((a) => (
              <li key={a.code}>{a.message}</li>
            ))}
          </ul>
        </Alert>
      ) : null}
      <UploadDropzone disabled={!canAdd} onStored={() => router.refresh()} />
      <form role="search" action="/documents" method="get" className="space-y-3">
        <div className="flex flex-wrap items-end gap-2">
          <div className="grow space-y-1">
            <label htmlFor="doc-search" className="block text-sm font-medium">
              Search your documents
            </label>
            <input
              id="doc-search"
              name="q"
              type="search"
              dir="auto"
              defaultValue={params.q ?? ""}
              maxLength={200}
              placeholder="A word from inside the document, in any language"
              className={FIELD}
            />
          </div>
          <button type="submit" className={`${BUTTON_PRIMARY} inline-flex items-center gap-2`}>
            <Search aria-hidden="true" className="size-4" />
            Search
          </button>
        </div>
        <details className="rounded-card border border-line-subtle p-3" open={filtered || undefined}>
          <summary className="cursor-pointer text-sm font-medium">Filters</summary>
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            <div className="space-y-1">
              <label htmlFor="f-type" className="block text-sm font-medium">
                Type
              </label>
              <select id="f-type" name="doc_type" className={FIELD} defaultValue={params.doc_type ?? ""}>
                <option value="">Any type</option>
                {types.map((t) => (
                  <option key={t.code} value={t.code}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="f-tag" className="block text-sm font-medium">
                Tag
              </label>
              <input id="f-tag" name="tag" className={FIELD} defaultValue={params.tag ?? ""} />
            </div>
            <fieldset className="space-y-1 text-sm">
              <legend className="font-medium">Show only</legend>
              {(
                [
                  ["needs_details", "Needs details"],
                  ["is_locked", "Password protected"],
                  ["is_sensitive", "Sensitive"],
                  ["include_superseded", "Include older versions"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex min-h-8 items-center gap-2">
                  <input type="checkbox" name={key} value="true" defaultChecked={check(key)} />
                  {label}
                </label>
              ))}
            </fieldset>
          </div>
          <div className="mt-3 flex gap-2">
            <button type="submit" className={BUTTON_SECONDARY}>
              Apply filters
            </button>
            <Link href="/documents" className={`${BUTTON_SECONDARY} inline-flex items-center`}>
              Clear
            </Link>
          </div>
        </details>
      </form>
      <div className="flex items-center gap-3 text-sm">
        <Link href="/documents?needs_details=true" className="underline">
          Needs details
        </Link>
        <Link href="/documents/bin" className="underline">
          Bin
        </Link>
      </div>
      {failed ? (
        <Alert tone="danger" title="Couldn't load documents" live>
          Check your connection and try again.
        </Alert>
      ) : null}
      <section aria-label="Documents">
        {rows.length === 0 && !failed ? (
          <p className="max-w-reading text-fg-secondary">
            {filtered
              ? "No documents match. Try fewer words or clear the filters. Search finds whole words only."
              : "Nothing here yet. Add statements, receipts, policies and papers above and they will be kept exactly as you give them."}
          </p>
        ) : null}
        <ul className="space-y-3">
          {rows.map((d) => (
            <li key={d.id} className="space-y-1 rounded-card border border-line-subtle bg-surface p-4">
              <div className="flex flex-wrap items-center gap-2">
                <FileText aria-hidden="true" className="size-4 text-fg-muted" />
                <Link href={`/documents/${d.id}`} dir="auto" className="font-medium underline">
                  {d.original_filename || "Document"}
                </Link>
                <span className="text-sm text-fg-secondary">{types.find((t) => t.code === d.doc_type)?.label ?? (d.doc_type || TYPE_LABEL_FALLBACK)}</span>
                <span className="text-sm text-fg-muted">{documentDate(d.document_date)}</span>
                <span className="text-sm text-fg-muted">{fileSize(d.size_bytes)}</span>
                {d.is_locked ? (
                  <span className="inline-flex items-center gap-1 text-xs">
                    <Lock aria-hidden="true" className="size-3" /> Password protected
                  </span>
                ) : null}
                {d.is_sensitive ? (
                  <span className="inline-flex items-center gap-1 text-xs">
                    <ShieldAlert aria-hidden="true" className="size-3" /> Sensitive
                  </span>
                ) : null}
                <ExtractionStatusBadge status={d.extraction_status} />
              </div>
              {d.snippets_withheld ? <p className="text-sm text-fg-muted">Matches this document. Confirm it&apos;s you to see where.</p> : null}
              {(d.snippets ?? []).map((s, i) => (
                <SearchSnippet key={i} snippet={s} />
              ))}
            </li>
          ))}
        </ul>
        {next ? (
          <Link href={nextHref(params, next)} className={`${BUTTON_SECONDARY} mt-3 inline-flex items-center`}>
            Show more
          </Link>
        ) : null}
      </section>
    </div>
  );
}
