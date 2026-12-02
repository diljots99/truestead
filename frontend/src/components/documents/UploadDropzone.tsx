"use client";

import { CircleAlert, CircleCheck, Copy, Loader, ShieldAlert, Upload } from "lucide-react";
import Link from "next/link";
import { useCallback, useRef, useState } from "react";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { fileSize, MAX_BATCH, MAX_UPLOAD_BYTES, PARALLEL_UPLOADS } from "@/lib/documents";

type Status = "waiting" | "uploading" | "stored" | "exists" | "refused" | "quarantined" | "failed";

interface Row {
  id: number;
  file: File;
  status: Status;
  reason?: string;
  documentId?: string;
}

const STATUS_WORD: Record<Status, string> = {
  waiting: "Waiting",
  uploading: "Sending",
  stored: "Stored",
  exists: "Already in your vault",
  refused: "Not stored",
  quarantined: "Blocked: unsafe file",
  failed: "Not stored",
};

function StatusIcon({ status }: { status: Status }) {
  const props = { "aria-hidden": true, className: "size-4 shrink-0" } as const;
  if (status === "stored") return <CircleCheck {...props} />;
  if (status === "exists") return <Copy {...props} />;
  if (status === "quarantined") return <ShieldAlert {...props} />;
  if (status === "refused" || status === "failed") return <CircleAlert {...props} />;
  return <Loader {...props} />;
}

async function send(file: File): Promise<Pick<Row, "status" | "reason" | "documentId">> {
  const body = new FormData();
  body.append("file", file);
  try {
    const response = await fetch("/api/v1/documents", {
      method: "POST",
      body,
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    });
    const json = (await response.json().catch(() => ({}))) as {
      deduplicated?: boolean;
      document?: { id: string };
      code?: string;
      detail?: string;
    };
    if (response.ok) {
      return { status: json.deduplicated ? "exists" : "stored", documentId: json.document?.id };
    }
    if (json.code === "file_quarantined") return { status: "quarantined", reason: json.detail };
    if (response.status === 503) return { status: "failed", reason: json.detail ?? "Files can't be checked right now. Try again shortly." };
    return { status: "refused", reason: json.detail ?? "That file couldn't be stored." };
  } catch {
    return { status: "failed", reason: "Check your connection and try again." };
  }
}

/**
 * Add one or many files (design-system "UploadDropzone"). Up to 4 send at once and 50 per batch.
 * Each file shows its own result, as an icon plus a word.
 */
export function UploadDropzone({ disabled = false, onStored }: { disabled?: boolean; onStored?: () => void }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [over, setOver] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const next = useRef(1);
  const input = useRef<HTMLInputElement>(null);

  const patch = useCallback((id: number, change: Partial<Row>) => {
    setRows((all) => all.map((r) => (r.id === id ? { ...r, ...change } : r)));
  }, []);

  const run = useCallback(
    async (queue: Row[]) => {
      const pending = [...queue];
      async function worker() {
        for (let row = pending.shift(); row; row = pending.shift()) {
          patch(row.id, { status: "uploading" });
          patch(row.id, await send(row.file));
        }
      }
      await Promise.all(Array.from({ length: Math.min(PARALLEL_UPLOADS, queue.length) }, worker));
      onStored?.();
    },
    [onStored, patch],
  );

  function add(list: FileList | File[]) {
    if (disabled) return;
    const files = Array.from(list);
    setNote(files.length > MAX_BATCH ? `Only the first ${MAX_BATCH} files were added. Add the rest next.` : null);
    const fresh: Row[] = files.slice(0, MAX_BATCH).map((file) => {
      const id = next.current++;
      if (file.size === 0) return { id, file, status: "refused", reason: "That file is empty." };
      if (file.size > MAX_UPLOAD_BYTES) {
        return { id, file, status: "refused", reason: `That file is ${fileSize(file.size)}. Files can be up to 50 MB.` };
      }
      return { id, file, status: "waiting" };
    });
    setRows((all) => [...all, ...fresh]);
    void run(fresh.filter((r) => r.status === "waiting"));
  }

  function retry(row: Row) {
    patch(row.id, { status: "waiting", reason: undefined });
    void run([{ ...row, status: "waiting" }]);
  }

  return (
    <section aria-label="Add documents" className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          add(e.dataTransfer.files);
        }}
        data-over={over || undefined}
        className={`flex flex-col items-center gap-2 rounded-card border-2 border-dashed p-6 text-center ${
          over ? "border-line-focus bg-bg-hover" : "border-line-input"
        } ${disabled ? "opacity-50" : ""}`}
      >
        <Upload aria-hidden="true" className="size-6 text-fg-muted" />
        <p className="text-sm text-fg-secondary">{over ? "Drop to add" : "Drag files here, or choose them"}</p>
        <p className="text-xs text-fg-muted">PDF, photos, spreadsheets, Word, email and text files, up to 50 MB each.</p>
        <input
          ref={input}
          id="vault-files"
          type="file"
          multiple
          hidden
          disabled={disabled}
          onChange={(e) => {
            if (e.target.files) add(e.target.files);
            e.target.value = "";
          }}
        />
        <button type="button" disabled={disabled} onClick={() => (input.current as HTMLInputElement).click()} className={BUTTON_SECONDARY}>
          Choose files
        </button>
        {disabled ? <p className="text-xs text-fg-muted">Only the owner can add documents.</p> : null}
      </div>
      {note ? <p className="text-sm text-fg-secondary">{note}</p> : null}
      <ul aria-live="polite" aria-busy={rows.some((r) => r.status === "uploading") || undefined} className="space-y-1 text-sm">
        {rows.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-2">
            <StatusIcon status={row.status} />
            <span dir="auto" className="font-medium">
              {row.file.name}
            </span>
            <span className="text-fg-muted">{fileSize(row.file.size)}</span>
            <span>{STATUS_WORD[row.status]}</span>
            {row.reason ? <span className="text-fg-secondary">{row.reason}</span> : null}
            {row.documentId ? (
              <Link href={`/documents/${row.documentId}`} className="underline">
                Open
              </Link>
            ) : null}
            {row.status === "failed" || row.status === "refused" ? (
              row.file.size > 0 && row.file.size <= MAX_UPLOAD_BYTES ? (
                <button type="button" onClick={() => retry(row)} className="underline">
                  Try again
                </button>
              ) : null
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
