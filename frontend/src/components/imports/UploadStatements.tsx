"use client";

import { CircleAlert, CircleCheck, Copy, Loader, Upload } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { csrfToken } from "@/lib/api/client";
import { fileSize } from "@/lib/documents";

type Status = "sending" | "read" | "exists" | "failed";
interface Row {
  id: number;
  name: string;
  size: number;
  status: Status;
  importId?: string;
  state?: string;
  reason?: string;
}

const WORD: Record<Status, string> = {
  sending: "Sending",
  read: "Received",
  exists: "Already imported",
  failed: "Not accepted",
};

function Icon({ status }: { status: Status }) {
  const props = { "aria-hidden": true, className: "size-4 shrink-0" } as const;
  if (status === "read") return <CircleCheck {...props} />;
  if (status === "exists") return <Copy {...props} />;
  if (status === "failed") return <CircleAlert {...props} />;
  return <Loader {...props} />;
}

/** Upload statements, one request per file (contracts/openapi.yaml POST /imports). */
export function UploadStatements({ onDone }: { onDone?: () => void }) {
  const [rows, setRows] = useState<Row[]>([]);

  async function send(file: File, id: number) {
    const body = new FormData();
    body.append("file", file);
    let patch: Partial<Row>;
    try {
      const response = await fetch("/api/v1/imports", {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken() },
      });
      const json = (await response.json().catch(() => ({}))) as {
        deduplicated?: boolean;
        import?: { id: string; state: string };
        detail?: string;
      };
      patch = response.ok
        ? { status: json.deduplicated ? "exists" : "read", importId: json.import?.id, state: json.import?.state }
        : { status: "failed", reason: json.detail ?? "That file was not accepted. Try again." };
    } catch {
      patch = { status: "failed", reason: "The connection dropped. Try again." };
    }
    setRows((all) => all.map((r) => (r.id === id ? { ...r, ...patch } : r)));
    onDone?.();
  }

  function pick(files: FileList | null) {
    if (!files) return;
    const start = rows.length;
    const added = Array.from(files).map((f, i) => ({ id: start + i, name: f.name, size: f.size, status: "sending" as Status }));
    setRows((all) => [...all, ...added]);
    Array.from(files).forEach((f, i) => void send(f, start + i));
  }

  return (
    <section aria-labelledby="upload-title" className="space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <h2 id="upload-title" className="text-lg font-semibold">
        Add statements
      </h2>
      <p className="text-sm text-fg-secondary">
        PDFs and spreadsheets from your bank or card. Each one is kept exactly as you give it, read, and checked against
        its own balances before anything is posted.
      </p>
      <label
        htmlFor="statement-files"
        className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-control border border-line-input bg-action-secondary px-4 text-sm font-medium hover:bg-action-secondary-hover"
      >
        <Upload aria-hidden="true" className="size-4" />
        Choose statements
      </label>
      <input
        id="statement-files"
        type="file"
        multiple
        accept=".pdf,.xlsx,.xls,.csv"
        className="sr-only"
        onChange={(e) => pick(e.target.files)}
      />
      {rows.length > 0 && (
        <ul className="divide-y divide-line-subtle">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <Icon status={r.status} />
              <span className="min-w-0 flex-1 truncate">{r.name}</span>
              <span className="text-fg-secondary">{fileSize(r.size)}</span>
              <span>{WORD[r.status]}</span>
              {r.reason && <span className="basis-full text-fg-secondary">{r.reason}</span>}
              {r.importId && (
                <Link className="underline" href={`/imports/${r.importId}`}>
                  Open
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
