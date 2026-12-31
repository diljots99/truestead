"use client";

import { Lock, ShieldAlert, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { DeletionImpactDialog } from "@/components/documents/DeletionImpactDialog";
import { DocumentViewer } from "@/components/documents/DocumentViewer";
import { ExtractionStatusBadge } from "@/components/documents/ExtractionStatusBadge";
import { LinkPicker } from "@/components/documents/LinkPicker";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { Tabs } from "@/components/ui/Tabs";
import { api, csrfToken } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { documentDate, fileSize } from "@/lib/documents";

type Detail = components["schemas"]["DocumentDetail"];
type DocType = components["schemas"]["DocumentType"];

/** One document: viewer, confirmed details with suggestions, links, versions, unlock and delete. */
export function DocumentDetailView({
  doc,
  types,
  isOwner = true,
  hideHeading = false,
}: {
  doc: Detail;
  types: DocType[];
  isOwner?: boolean;
  /** The new design shows its own page header and figures above this view. */
  hideHeading?: boolean;
}) {
  const router = useRouter();
  const documentId = doc.id;
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [form, setForm] = useState({
    doc_type: doc.doc_type ?? "",
    document_date: doc.document_date ?? "",
    issuer_name: doc.issuer_name ?? "",
    expires_on: doc.expires_on ?? "",
    renew_by: doc.renew_by ?? "",
    tags: (doc.tags ?? []).join(", "),
    notes: doc.notes ?? "",
    is_sensitive: doc.is_sensitive,
  });
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [label, setLabel] = useState("Mine");
  const load = () => router.refresh();

  async function save(extra: Record<string, unknown> = {}) {
    setBusy(true);
    setProblem(null);
    setSaved(false);
    const { error } = await api.PATCH("/documents/{documentId}", {
      params: { path: { documentId } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        details_version: doc.details_version,
        doc_type: form.doc_type || null,
        document_date: form.document_date || null,
        issuer_name: form.issuer_name || null,
        expires_on: form.expires_on || null,
        renew_by: form.renew_by || null,
        tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
        notes: form.notes,
        ...(isOwner ? { is_sensitive: form.is_sensitive } : {}),
        ...extra,
      },
    });
    setBusy(false);
    if (error) return setProblem(problemText(error, "Couldn't save the details. Reload and try again."));
    setSaved(true);
    load();
  }

  async function unlock() {
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/documents/{documentId}/unlock", {
      params: { path: { documentId } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        password,
        ...(remember && form.issuer_name && form.doc_type
          ? { remember: { issuer_name: form.issuer_name, doc_type: form.doc_type, label } }
          : {}),
      },
    });
    setBusy(false);
    setPassword("");
    if (error) return setProblem(problemText(error, "That password didn't open the file."));
    load();
  }

  async function unlink(linkId: string) {
    await api.DELETE("/document-links/{linkId}", { params: { path: { linkId } }, headers: { "X-CSRFToken": csrfToken() } });
    load();
  }

  const field = (id: string, label: string, key: keyof typeof form, type = "text") => (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <input id={id} type={type} dir="auto" className={FIELD} value={String(form[key])} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </div>
  );

  return (
    <div className="space-y-6">
      <header className={hideHeading ? "hidden" : "space-y-1"}>
        <h1 dir="auto" className="font-serif text-3xl font-semibold">
          {doc.original_filename || "Document"}
        </h1>
        <p className="flex flex-wrap items-center gap-2 text-sm text-fg-secondary">
          <span>{fileSize(doc.size_bytes)}</span>
          <span>{documentDate(doc.document_date)}</span>
          <ExtractionStatusBadge status={doc.extraction_status} />
          {doc.is_locked ? (
            <span className="inline-flex items-center gap-1">
              <Lock aria-hidden="true" className="size-3" /> Password protected
            </span>
          ) : null}
          {doc.is_sensitive ? (
            <span className="inline-flex items-center gap-1">
              <ShieldAlert aria-hidden="true" className="size-3" /> Sensitive
            </span>
          ) : null}
          {!doc.is_latest_version ? <span>An older version</span> : null}
        </p>
        <p className="text-xs text-fg-muted">Fingerprint {doc.sha256.slice(0, 16)}… (the file itself never changes)</p>
      </header>
      {problem ? (
        <Alert tone="danger" title="Something went wrong" live>
          {problem}
        </Alert>
      ) : null}
      {doc.is_locked ? (
        <form
          className="space-y-2 rounded-card border border-line-subtle p-3"
          onSubmit={(e) => {
            e.preventDefault();
            void unlock();
          }}
        >
          <label htmlFor="file-password" className="block text-sm font-medium">
            File password
          </label>
          <input id="file-password" type="password" autoComplete="off" className={FIELD} value={password} onChange={(e) => setPassword(e.target.value)} />
          {isOwner ? (
            <>
              <label className="flex min-h-8 items-center gap-2 text-sm">
                <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                Remember it for this issuer and type (it can never be shown again)
              </label>
              {remember ? (
                <div className="space-y-1">
                  <label htmlFor="pw-label" className="block text-sm font-medium">
                    Name for this password
                  </label>
                  <input id="pw-label" className={FIELD} value={label} onChange={(e) => setLabel(e.target.value)} />
                  {!form.issuer_name || !form.doc_type ? <p className="text-xs text-fg-muted">Set the issuer and type below first.</p> : null}
                </div>
              ) : null}
            </>
          ) : null}
          <button type="submit" disabled={busy || !password} className={BUTTON_PRIMARY}>
            {busy ? "Checking…" : "Unlock to read"}
          </button>
        </form>
      ) : null}
      <DocumentViewer key={doc.is_locked ? "locked" : "open"} documentId={documentId} title={doc.original_filename || "document"} />
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <h2 className="text-lg font-semibold">Details</h2>
        {doc.doc_type === null || doc.doc_type === undefined ? (
          <Alert tone="info" title="This document needs details">
            Pick its type and date so you can find it later.
          </Alert>
        ) : null}
        {doc.suggestions.length > 0 ? (
          <div className="space-y-1 rounded-card border border-line-subtle p-3 text-sm">
            <p className="font-medium">Suggested from the document (nothing is saved until you accept)</p>
            <ul className="space-y-1">
              {doc.suggestions.map((s) => (
                <li key={`${s.field}-${s.value}`} className="flex flex-wrap items-center gap-2">
                  <span>
                    {s.field.replace("_", " ")}: <bdi dir="auto">{s.value}</bdi>
                  </span>
                  <span className="text-xs text-fg-muted">({s.confidence} confidence)</span>
                  <button type="button" className="underline" onClick={() => void save({ accept_suggestions: [s.field] })}>
                    Use this
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        <div className="grid gap-3 md:grid-cols-2">
          <div className="space-y-1">
            <label htmlFor="d-type" className="block text-sm font-medium">
              Type
            </label>
            <select id="d-type" className={FIELD} value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>
              <option value="">Not set</option>
              {types.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
          {field("d-date", "Document date", "document_date", "date")}
          {field("d-issuer", "Issuer", "issuer_name")}
          {field("d-tags", "Tags (separate with commas)", "tags")}
          {field("d-expires", "Expires on", "expires_on", "date")}
          {field("d-renew", "Renew by", "renew_by", "date")}
        </div>
        <div className="space-y-1">
          <label htmlFor="d-notes" className="block text-sm font-medium">
            Notes
          </label>
          <textarea id="d-notes" dir="auto" rows={3} maxLength={2000} className={`${FIELD} py-2`} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          <p className="text-xs text-fg-muted">Don&apos;t put account numbers in tags or notes.</p>
        </div>
        {isOwner ? (
          <label className="flex min-h-8 items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_sensitive} onChange={(e) => setForm({ ...form, is_sensitive: e.target.checked })} />
            Sensitive: confirm it&apos;s you before it is opened
          </label>
        ) : null}
        <div className="flex items-center gap-3">
          <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
            {busy ? "Saving…" : "Save details"}
          </button>
          {saved ? (
            <span role="status" className="text-sm text-fg-secondary">
              Details saved.
            </span>
          ) : null}
        </div>
      </form>
      <Tabs
        label="More about this document"
        tabs={[
          { id: "links", label: "Linked records", count: doc.links?.length ?? 0 },
          { id: "versions", label: "Versions", count: doc.versions.length },
        ]}
        render={(id) =>
          id === "links" ? (
            <div className="space-y-3">
              {(doc.links ?? []).length === 0 ? <p className="text-sm text-fg-secondary">Not linked to any record yet.</p> : null}
              <ul className="space-y-1 text-sm">
                {(doc.links ?? []).map((l) => (
                  <li key={l.id} className="flex flex-wrap items-center gap-2">
                    <bdi dir="auto">{l.label || l.target_type}</bdi>
                    {l.locator?.page ? <span className="text-fg-muted">page {l.locator.page}</span> : null}
                    {l.locator?.row ? <span className="text-fg-muted">row {l.locator.row}</span> : null}
                    {l.is_evidence ? <span className="rounded-badge border border-line-subtle px-2 text-xs">Proof</span> : null}
                    <button type="button" className="underline" onClick={() => void unlink(l.id)}>
                      Remove link
                    </button>
                  </li>
                ))}
              </ul>
              <LinkPicker documentId={documentId} onLinked={load} />
            </div>
          ) : (
            <div className="space-y-2 text-sm">
              {doc.versions.length <= 1 ? <p className="text-fg-secondary">This is the only version.</p> : null}
              <ol className="space-y-1">
                {doc.versions.map((v) => (
                  <li key={v.id}>
                    {v.id === documentId ? "This one" : <Link className="underline" href={`/documents/${v.id}`}>Open</Link>} · {documentDate(v.document_date)}
                    {v.is_current ? " · newest" : ""}
                  </li>
                ))}
              </ol>
              <SupersedeForm documentId={documentId} onChange={load} current={doc.supersedes_id ?? null} version={doc.details_version} />
            </div>
          )
        }
      />
      <div className="flex gap-2">
        <button type="button" onClick={() => setDeleting(true)} className={`${BUTTON_SECONDARY} inline-flex items-center gap-2`}>
          <Trash2 aria-hidden="true" className="size-4" /> Delete
        </button>
      </div>
      {deleting ? <DeletionImpactDialog documentId={documentId} onClose={() => setDeleting(false)} onDeleted={() => router.push("/documents")} /> : null}
    </div>
  );
}

function SupersedeForm({ documentId, current, version, onChange }: { documentId: string; current: string | null; version: number; onChange: () => void }) {
  const [older, setOlder] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  async function set(value: string | null) {
    setProblem(null);
    const { error } = await api.PATCH("/documents/{documentId}", {
      params: { path: { documentId } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { details_version: version, supersedes_id: value },
    });
    if (error) return setProblem(problemText(error, "Couldn't change the version link."));
    onChange();
  }
  return (
    <div className="space-y-2">
      {problem ? <Alert tone="danger" title="Not changed" live>{problem}</Alert> : null}
      {current ? (
        <button type="button" className="underline" onClick={() => void set(null)}>
          This no longer replaces the older document
        </button>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <div className="space-y-1">
            <label htmlFor="older-id" className="block text-sm font-medium">
              This replaces the document with id
            </label>
            <input id="older-id" className={FIELD} value={older} onChange={(e) => setOlder(e.target.value)} />
          </div>
          <button type="button" disabled={!older.trim()} className={BUTTON_SECONDARY} onClick={() => void set(older.trim())}>
            This replaces it
          </button>
        </div>
      )}
    </div>
  );
}
