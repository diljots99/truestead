"use client";

import { Download, HeartPulse, KeyRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { KeyValue, SectionCard, StatGrid } from "@/components/ui/Page";
import { api, csrfToken } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { fileSize } from "@/lib/documents";

type Health = components["schemas"]["VaultHealth"];
type Saved = components["schemas"]["SavedPassword"];

function when(value?: string | null): string {
  return value ? new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "Never";
}

function run(value: Health["last_backup"]): string {
  return value ? `${value.status}, ${when(value.finished_at ?? value.started_at)}` : "Never";
}

/** The prototype's three tiles. Health is worked out when the page loads, so that is when it was checked. */
function tiles(health: Health | null) {
  if (!health) {
    const note = "The vault health could not be loaded.";
    return ["State", "Documents", "Last checked"].map((title) => ({ title, value: "Unknown", note }));
  }
  return [
    { title: "State", value: health.alerts?.length ? "Needs attention" : "Everything looks fine" },
    { title: "Documents", value: health.documents },
    { title: "Last checked", value: "Just now", note: "Checked when this page was loaded." },
  ];
}

/** Vault health, saved file passwords (never shown) and the full export. */
export function VaultSettings({ health, saved, newDesign = false }: { health: Health | null; saved: Saved[]; newDesign?: boolean }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [exportInfo, setExportInfo] = useState<{ token: string; count: number; bytes: number } | null>(null);
  const load = () => router.refresh();

  async function remove(id: string) {
    await api.DELETE("/file-passwords/{passwordId}", { params: { path: { passwordId: id } }, headers: { "X-CSRFToken": csrfToken() } });
    load();
  }

  async function requestExport() {
    setProblem(null);
    const { data, error, response } = await api.POST("/document-exports", { headers: { "X-CSRFToken": csrfToken() } });
    if (response.status === 401) return setProblem("Confirm it's you first, then ask for the export again.");
    if (error || !data) return setProblem(problemText(error, "Couldn't start the export."));
    setExportInfo({ token: data.token, count: data.document_count, bytes: data.approx_bytes });
  }

  const alert = problem ? (
    <Alert tone="danger" title="Something went wrong" live>
      {problem}
    </Alert>
  ) : null;
  const passwords = (
    <>
      <p className="max-w-reading text-sm text-fg-secondary">
        Used to open new statements from the same issuer automatically. They are kept encrypted and can never be shown again.
      </p>
      {saved.length === 0 ? <p className="text-sm text-fg-secondary">No saved passwords.</p> : null}
      <ul className="space-y-1 text-sm">
        {saved.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-2">
            <span dir="auto">
              {s.label} · {s.issuer_name} · {s.doc_type}
            </span>
            <button type="button" className="underline" onClick={() => void remove(s.id)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
    </>
  );
  const exportAll = (
    <>
      <p className="max-w-reading text-sm text-fg-secondary">
        A ZIP of every original exactly as stored, with an index and a checksum list so you can verify it. It never includes saved
        passwords or extracted text.
      </p>
      {exportInfo ? (
        <p className="text-sm">
          {exportInfo.count} documents, about {fileSize(exportInfo.bytes)}.{" "}
          <a className="underline" href={`/api/v1/document-exports/${exportInfo.token}`}>
            Download the archive
          </a>{" "}
          (the link works for 10 minutes).
        </p>
      ) : (
        <button type="button" className={BUTTON_PRIMARY} onClick={() => void requestExport()}>
          Prepare the export
        </button>
      )}
    </>
  );

  if (newDesign) {
    return (
      <div className="space-y-6">
        {alert}
        <StatGrid items={tiles(health)} />
        <button type="button" className={BUTTON_SECONDARY} onClick={load}>
          Refresh
        </button>
        {health?.alerts?.length ? (
          <Alert tone="danger" title="This needs attention" live>
            <ul className="list-disc ps-5">
              {health.alerts.map((a) => (
                <li key={a.code}>{a.message}</li>
              ))}
            </ul>
          </Alert>
        ) : null}
        {health ? (
          <SectionCard title="Details">
            <KeyValue
              rows={[
                ["Password protected", health.locked],
                ["Blocked as unsafe", health.quarantined],
                ["Need details", health.needs_details],
                ["Last backup", run(health.last_backup)],
                ["Last restore test", run(health.last_restore_test)],
                ["Files that failed their check", health.integrity.failures ?? 0],
              ]}
            />
          </SectionCard>
        ) : null}
        <SectionCard title="Saved file passwords">{passwords}</SectionCard>
        <SectionCard title="Export everything">{exportAll}</SectionCard>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {alert}
      <section aria-labelledby="health-h" className="space-y-3">
        <h2 id="health-h" className="flex items-center gap-2 text-lg font-semibold">
          <HeartPulse aria-hidden="true" className="size-5" /> Vault health
        </h2>
        {health ? (
          <>
            {health.alerts?.length ? (
              <Alert tone="danger" title="This needs attention" live>
                <ul className="list-disc ps-5">
                  {health.alerts.map((a) => (
                    <li key={a.code}>{a.message}</li>
                  ))}
                </ul>
              </Alert>
            ) : (
              <Alert tone="success" title="Everything looks fine" />
            )}
            <dl className="grid max-w-xl grid-cols-2 gap-x-6 gap-y-1 text-sm">
              <dt>Documents</dt>
              <dd>{health.documents}</dd>
              <dt>Password protected</dt>
              <dd>{health.locked}</dd>
              <dt>Blocked as unsafe</dt>
              <dd>{health.quarantined}</dd>
              <dt>Need details</dt>
              <dd>{health.needs_details}</dd>
              <dt>Last backup</dt>
              <dd>{run(health.last_backup)}</dd>
              <dt>Last restore test</dt>
              <dd>{run(health.last_restore_test)}</dd>
              <dt>Files that failed their check</dt>
              <dd>{health.integrity.failures ?? 0}</dd>
            </dl>
          </>
        ) : (
          <p className="text-sm text-fg-secondary">Loading…</p>
        )}
      </section>
      <section aria-labelledby="pw-h" className="space-y-3">
        <h2 id="pw-h" className="flex items-center gap-2 text-lg font-semibold">
          <KeyRound aria-hidden="true" className="size-5" /> Saved file passwords
        </h2>
        {passwords}
      </section>
      <section aria-labelledby="export-h" className="space-y-3">
        <h2 id="export-h" className="flex items-center gap-2 text-lg font-semibold">
          <Download aria-hidden="true" className="size-5" /> Export everything
        </h2>
        {exportAll}
        <button type="button" className={BUTTON_SECONDARY} onClick={load}>
          Refresh
        </button>
      </section>
    </div>
  );
}
