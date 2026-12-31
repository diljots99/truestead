"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { UploadStatements } from "@/components/imports/UploadStatements";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable, StatusChip } from "@/components/ui/Page";
import { call, type ImportSummary, REASON_WORDS, shortDate, STATE_WORDS } from "@/lib/imports";

export interface WaitingImport {
  import_id?: string;
  reason: string;
  action: string;
}

export interface MonthRow {
  account_id: string;
  name: string;
  last4?: string | null;
  status: string;
}

interface Row {
  key: string;
  importId?: string;
  file: string;
  account: string;
  status: string;
  tone: "success" | "warning" | "neutral" | "danger";
  needed: string;
  undo: boolean;
}

const words = (r: ImportSummary) =>
  `${r.institution_code ?? "Statement"}, ${shortDate(r.period_start)} to ${shortDate(r.period_end)}`;

function buildRows(
  waiting: WaitingImport[],
  recent: ImportSummary[],
  today: ImportSummary[],
  overview: MonthRow[],
  accounts: Record<string, string>,
): Row[] {
  const need = new Map<string, string[]>();
  const reasons = new Map<string, string[]>();
  for (const w of waiting) {
    if (!w.import_id) continue;
    need.set(w.import_id, [...(need.get(w.import_id) ?? []), w.action]);
    reasons.set(w.import_id, [...(reasons.get(w.import_id) ?? []), REASON_WORDS[w.reason] ?? w.reason]);
  }
  const posted = new Set(today.map((r) => r.id));
  const all = [...recent, ...today.filter((t) => !recent.some((r) => r.id === t.id))];
  const rows: Row[] = all.map((r) => ({
    key: r.id,
    importId: r.id,
    file: words(r),
    account: (r.account_id && accounts[r.account_id]) || "Not known",
    status: reasons.get(r.id)?.join(", ") ?? (posted.has(r.id) ? "Posted today" : (STATE_WORDS[r.state] ?? r.state)),
    tone: reasons.has(r.id) ? "warning" : r.state === "failed" ? "danger" : r.state === "posted" ? "success" : "neutral",
    needed: need.get(r.id)?.join(". ") ?? "Nothing",
    undo: posted.has(r.id),
  }));
  for (const [id, actions] of need) {
    if (all.some((r) => r.id === id)) continue;
    rows.push({
      key: id,
      importId: id,
      file: "Statement",
      account: "Not known",
      status: reasons.get(id)!.join(", "),
      tone: "warning",
      needed: actions.join(". "),
      undo: false,
    });
  }
  for (const m of overview) {
    if (m.status !== "missing") continue;
    rows.push({
      key: `missing-${m.account_id}`,
      file: "This month's statement",
      account: m.last4 ? `${m.name} ··${m.last4}` : m.name,
      status: "Not received",
      tone: "warning",
      needed: "Add this month's statement",
      undo: false,
    });
  }
  // What needs you comes first.
  return rows.sort((a, b) => Number(a.needed === "Nothing") - Number(b.needed === "Nothing"));
}

/** The prototype's Imports screen: what is waiting and what arrived, then add more. */
export function ImportsScreen({
  waiting,
  recent,
  today,
  overview,
  accounts,
}: {
  waiting: WaitingImport[];
  recent: ImportSummary[];
  today: ImportSummary[];
  overview: MonthRow[];
  accounts: Record<string, string>;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function undo(id: string) {
    const reason = window.prompt("Why are you undoing this import?");
    if (!reason?.trim()) return;
    setBusy(id);
    setProblem(null);
    const result = await call(`/imports/${id}/undo`, "POST", { reason });
    setBusy(null);
    if (!result.ok) setProblem(result.data.detail ?? "That could not be undone. Nothing changed.");
    else router.refresh();
  }

  const rows = buildRows(waiting, recent, today, overview, accounts);
  return (
    <div className="space-y-4">
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}
      <ProtoTable
        caption="Statements waiting for you and recent imports"
        columns={[{ h: "File" }, { h: "Account" }, { h: "Status" }, { h: "What is needed" }, { h: "Action" }]}
        rows={rows.map((r) => [
          r.file,
          r.account,
          <StatusChip key="s" tone={r.tone}>
            {r.status}
          </StatusChip>,
          r.needed,
          r.importId ? (
            <span key="a" className="flex flex-wrap gap-2">
              <Link href={`/imports/${r.importId}`} className={`${BUTTON_SECONDARY} inline-flex items-center`}>
                Open<span className="sr-only"> {r.file}</span>
              </Link>
              {r.undo ? (
                <button
                  type="button"
                  className={BUTTON_SECONDARY}
                  disabled={busy === r.importId}
                  onClick={() => void undo(r.importId!)}
                >
                  Undo this import
                </button>
              ) : null}
            </span>
          ) : null,
        ])}
      />
      <UploadStatements onDone={() => router.refresh()} />
    </div>
  );
}
