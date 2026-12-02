"use client";

import { Paperclip } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { documentDate, fileSize as vaultFileSize, MAX_UPLOAD_BYTES } from "@/lib/documents";

type Attachment = components["schemas"]["Attachment"] & {
  /** Added by the vault (F09): the source document was deleted but its fingerprint, type and date remain. */
  source_document_deleted?: boolean;
  marker?: { sha256?: string; doc_type?: string | null; document_date?: string | null } | null;
};
type VaultDocument = components["schemas"]["DocumentSummary"];

const MAX_BYTES = MAX_UPLOAD_BYTES;

/** Size as people say it: "1.4 MB". */
export const fileSize = vaultFileSize;

/** Receipts and other evidence on an entry (F01 US8). Files are kept exactly as uploaded. */
export function Attachments({ entryId, attachments }: { entryId: string; attachments: Attachment[] }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function upload(form: HTMLFormElement) {
    const input = form.elements.namedItem("file") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file || file.size === 0) {
      setProblem("Choose a file to attach.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setProblem(`That file is ${fileSize(file.size)}. Files can be up to 50 MB.`);
      return;
    }
    const evidence = (form.elements.namedItem("is_evidence") as HTMLInputElement).checked;
    const data = new FormData();
    data.append("file", file);
    data.append("is_evidence", evidence ? "true" : "false");
    setBusy(true);
    setProblem(null);
    setNotice(null);
    const { data: saved, error } = await api.POST("/entries/{entryId}/attachments", {
      params: { path: { entryId }, header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { file: file as unknown as string, is_evidence: evidence },
      bodySerializer: () => data,
    });
    setBusy(false);
    if (error || !saved) {
      setProblem(problemText(error, "Couldn't attach this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    if (saved.deduplicated) setNotice("You had already attached this file, so the existing copy is linked.");
    form.reset();
    router.refresh();
  }

  return (
    <section aria-labelledby="attachments-heading" className="space-y-3">
      <h2 id="attachments-heading" className="text-lg font-semibold">
        Attachments
      </h2>
      {attachments.length === 0 ? (
        <p className="text-sm text-fg-secondary">Nothing attached yet.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {attachments.map((a) => (
            <li key={a.document_id} className="flex flex-wrap items-center gap-2">
              <Paperclip aria-hidden="true" className="size-4 text-fg-muted" />
              {a.source_document_deleted ? (
                <span>
                  Source document deleted
                  {a.marker?.sha256 ? ` (fingerprint ${a.marker.sha256.slice(0, 12)}…` : ""}
                  {a.marker?.sha256 ? `, ${a.marker.doc_type ?? "type not set"}, ${documentDate(a.marker.document_date)})` : ""}
                </span>
              ) : (
                <>
                  <a href={`/api/v1/documents/${a.document_id}/content`} className="text-fg-link underline" download>
                    {a.original_filename || "Attachment"}
                  </a>
                  <span className="text-fg-muted">{fileSize(a.size_bytes ?? 0)}</span>
                </>
              )}
              {a.is_evidence ? <span className="rounded-badge border border-line-subtle px-2 text-xs">Evidence</span> : null}
            </li>
          ))}
        </ul>
      )}
      {notice ? <Alert tone="info" title={notice} /> : null}
      {problem ? (
        <Alert tone="danger" title="Not attached" live>
          {problem}
        </Alert>
      ) : null}
      <form
        className="flex flex-wrap items-end gap-3"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void upload(event.currentTarget);
        }}
      >
        <div className="space-y-1">
          <label htmlFor="attach-file" className="block text-sm font-medium">
            Attach a file
          </label>
          <input id="attach-file" name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.heic,.xls,.xlsx,.csv,.eml,.docx,.txt" className={FIELD} />
        </div>
        <label className="flex min-h-10 items-center gap-2 text-sm">
          <input type="checkbox" name="is_evidence" />
          This is the receipt or bill
        </label>
        <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Attaching…" : "Attach"}
        </button>
      </form>
      <LinkExisting entryId={entryId} />
    </section>
  );
}

/** Link a document that is already in the vault to this entry, found by a word inside it. */
function LinkExisting({ entryId }: { entryId: string }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [found, setFound] = useState<VaultDocument[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function search() {
    setProblem(null);
    const { data, error } = await api.GET("/documents", { params: { query: q.trim() ? { q: q.trim() } : {} } });
    if (error || !data) return setProblem(problemText(error, "Couldn't search your documents."));
    setFound(data.results ?? []);
  }

  async function link(documentId: string) {
    setProblem(null);
    const { error } = await api.POST("/documents/{documentId}/links", {
      params: { path: { documentId }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { target_type: "journal_entry", target_id: entryId, is_evidence: true },
    });
    if (error) return setProblem(problemText(error, "Couldn't link this document."));
    setFound(null);
    setQ("");
    router.refresh();
  }

  return (
    <div className="space-y-2">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <div className="space-y-1">
          <label htmlFor="link-existing" className="block text-sm font-medium">
            Or link a document you already have
          </label>
          <input id="link-existing" dir="auto" className={FIELD} value={q} onChange={(e) => setQ(e.target.value)} placeholder="A word from inside it" />
        </div>
        <button type="submit" className={BUTTON_SECONDARY}>
          Find documents
        </button>
      </form>
      {problem ? (
        <Alert tone="danger" title="Not linked" live>
          {problem}
        </Alert>
      ) : null}
      {found && found.length === 0 ? <p className="text-sm text-fg-secondary">No documents match.</p> : null}
      <ul className="space-y-1 text-sm">
        {(found ?? []).map((d) => (
          <li key={d.id} className="flex items-center gap-2">
            <span dir="auto">{d.original_filename || "Document"}</span>
            <button type="button" className="underline" onClick={() => void link(d.id)}>
              Link to this entry
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Edit the note on an entry. The money on the entry never changes; every edit is kept (FR-030). */
export function NoteEditor({ entryId, note }: { entryId: string; note: string | null | undefined }) {
  const router = useRouter();
  const [text, setText] = useState(note ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setProblem(null);
    setSaved(false);
    const { error } = await api.PUT("/entries/{entryId}/notes", {
      params: { path: { entryId } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { text },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save the note. Check your connection and try again."));
      return;
    }
    setSaved(true);
    router.refresh();
  }

  return (
    <section aria-labelledby="note-heading" className="space-y-2">
      <h2 id="note-heading" className="text-lg font-semibold">
        Note
      </h2>
      {problem ? (
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      <label htmlFor="entry-note" className="sr-only">
        Note for this entry
      </label>
      <textarea
        id="entry-note"
        rows={3}
        maxLength={10000}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setSaved(false);
        }}
        placeholder="For example: paid for mum's medicines"
        className={`${FIELD} py-2`}
      />
      <div className="flex items-center gap-3">
        <button type="button" disabled={busy || text === (note ?? "")} onClick={() => void save()} className={BUTTON_SECONDARY}>
          {busy ? "Saving…" : "Save note"}
        </button>
        {saved ? <span role="status" className="text-sm text-fg-secondary">Note saved.</span> : null}
      </div>
    </section>
  );
}
