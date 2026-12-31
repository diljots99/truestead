"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { DeletionImpactDialog } from "@/components/documents/DeletionImpactDialog";
import { UploadDropzone } from "@/components/documents/UploadDropzone";
import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import type { components } from "@/lib/api/schema";
import { documentDate, TYPE_LABEL_FALLBACK } from "@/lib/documents";

type Summary = components["schemas"]["DocumentSummary"];
type DocType = components["schemas"]["DocumentType"];

/** The prototype's Documents list: search, then one table (Name, Kind, Added, Action), then links to One document and Bin. */
export function DocumentsScreen({
  rows,
  types,
  q,
  next,
  failed = false,
  alerts = [],
}: {
  rows: Summary[];
  types: DocType[];
  q: string;
  next: string | null;
  failed?: boolean;
  alerts?: { code?: string; message?: string }[];
}) {
  const router = useRouter();
  const [binning, setBinning] = useState<string | null>(null);
  const kind = (d: Summary) => types.find((t) => t.code === d.doc_type)?.label ?? (d.doc_type || TYPE_LABEL_FALLBACK);
  return (
    <div className="space-y-4">
      {alerts.length > 0 ? (
        <Alert tone="danger" title="The vault needs attention" live>
          <ul className="list-disc ps-5">
            {alerts.map((a) => (
              <li key={a.code}>{a.message}</li>
            ))}
          </ul>
        </Alert>
      ) : null}
      <div id="upload">
        <UploadDropzone onStored={() => router.refresh()} />
      </div>
      <form role="search" action="/documents" method="get" className="flex flex-wrap items-end gap-2">
        <div className="grow space-y-1">
          <label htmlFor="dq" className="block text-sm font-medium">
            Search documents
          </label>
          <input id="dq" name="q" type="search" dir="auto" defaultValue={q} maxLength={200} className={FIELD} />
        </div>
        <button type="submit" className={`${BUTTON_PRIMARY} inline-flex items-center gap-2`}>
          <Search aria-hidden="true" className="size-4" />
          Search
        </button>
      </form>
      {failed ? (
        <Alert tone="danger" title="Couldn't load documents" live>
          Check your connection and try again.
        </Alert>
      ) : rows.length === 0 ? (
        <EmptyState
          title={q ? "No documents match" : "No documents yet"}
          body={
            q
              ? "Try fewer words. Search finds whole words only."
              : "Upload statements, receipts, policies and papers. They are kept exactly as you give them."
          }
        />
      ) : (
        <ProtoTable
          caption="Documents, kept exactly as you gave them"
          columns={[{ h: "Name" }, { h: "Kind" }, { h: "Added" }, { h: "Action" }]}
          rows={rows.map((d) => [
            <Link key="n" href={`/documents/${d.id}`} dir="auto" className="text-fg-link underline">
              {d.original_filename || "Document"}
            </Link>,
            kind(d),
            documentDate(d.document_date ?? d.uploaded_at),
            <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => setBinning(d.id)}>
              Move to bin<span className="sr-only"> {d.original_filename || "document"}</span>
            </button>,
          ])}
        />
      )}
      {next ? (
        <Link href={`/documents?${new URLSearchParams({ ...(q ? { q } : {}), cursor: next }).toString()}`} className={`${BUTTON_SECONDARY} inline-flex items-center`}>
          Show more
        </Link>
      ) : null}
      <p>
        <Link href="/documents/bin" className="text-fg-link underline">
          Bin
        </Link>
        {" · "}
        <Link href="/documents?needs_details=true" className="text-fg-link underline">
          Needs details
        </Link>
      </p>
      {binning ? <DeletionImpactDialog documentId={binning} onClose={() => setBinning(null)} onDeleted={() => { setBinning(null); router.refresh(); }} /> : null}
    </div>
  );
}
