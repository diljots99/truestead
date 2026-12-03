"use client";

import { useRef, useState } from "react";

import { CheckBadge } from "@/components/reports/CheckBadge";
import { ReportStamp } from "@/components/reports/ReportStamp";
import { StatementTable } from "@/components/reports/StatementTable";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import {
  COMPARISONS,
  type GeneratedReport,
  REPORT_TYPES,
  buildParams,
  failedChecks,
  monthRange,
} from "@/lib/reports";

async function post(path: string, body: unknown, headers: Record<string, string> = {}) {
  const response = await fetch(`/api/v1${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken(), ...headers },
    body: JSON.stringify(body),
  });
  const data = (await response.json().catch(() => null)) as Record<string, unknown> | null;
  return { ok: response.ok, status: response.status, data };
}

/** Pick a report and a month, see it, then save it or export it to Excel. */
export function ReportBuilder({ today }: { today: string }) {
  const initial = monthRange(today);
  const [type, setType] = useState<string>(REPORT_TYPES[0].value);
  const [start, setStart] = useState(initial.start);
  const [end, setEnd] = useState(initial.end);
  const [comparison, setComparison] = useState<string>(COMPARISONS[0].value);
  const [report, setReport] = useState<GeneratedReport | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const exportKey = useRef(newIdempotencyKey());

  async function generate() {
    setBusy(true);
    setProblem(null);
    setNotice(null);
    const result = await post(
      "/reports/generate",
      buildParams(type, start, end, "responsibility", comparison),
    );
    setBusy(false);
    if (!result.ok) {
      setReport(null);
      setProblem(problemText(result.data, "Couldn't make the report. Check the dates and try again."));
      return;
    }
    setReport(result.data as unknown as GeneratedReport);
  }

  async function exportExcel() {
    setBusy(true);
    setProblem(null);
    const result = await post(
      "/report-exports",
      { params: buildParams(type, start, end, "responsibility", comparison), format: "xlsx" },
      { "Idempotency-Key": exportKey.current },
    );
    setBusy(false);
    if (result.status === 401) {
      setProblem("Confirm it's you first: sign in again, then export.");
      return;
    }
    if (!result.ok || result.data?.status !== "succeeded") {
      setProblem(problemText(result.data, "The file couldn't be made. Nothing was saved. Try again."));
      return;
    }
    exportKey.current = newIdempotencyKey();
    setNotice("Saved to your document vault as an Excel file.");
  }

  const failed = report ? failedChecks(report) : [];
  return (
    <div className="space-y-4">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          void generate();
        }}
      >
        <label className="space-y-1 text-sm">
          <span className="block font-medium">Report</span>
          <select className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
            {REPORT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="block font-medium">Compare</span>
          <select className={FIELD} value={comparison} onChange={(e) => setComparison(e.target.value)}>
            {COMPARISONS.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="block font-medium">From</span>
          <input className={FIELD} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label className="space-y-1 text-sm">
          <span className="block font-medium">To</span>
          <input className={FIELD} type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        </label>
        <button type="submit" className={BUTTON_PRIMARY} disabled={busy}>
          Show report
        </button>
        {report ? (
          <button
            type="button"
            className={BUTTON_SECONDARY}
            disabled={busy}
            onClick={() => void exportExcel()}
          >
            Export to Excel
          </button>
        ) : null}
      </form>
      {problem ? (
        <Alert tone="danger" title="That didn't work" live>
          {problem}
        </Alert>
      ) : null}
      {notice ? (
        <Alert tone="success" title="Export saved">
          {notice}
        </Alert>
      ) : null}
      {report ? (
        <div className="space-y-4">
          <ReportStamp stamp={report.stamp} />
          {failed.length > 0 ? (
            <Alert tone="danger" title="Some checks failed" live>
              Don&apos;t rely on these figures until the differences below are explained.
            </Alert>
          ) : null}
          {report.statements.map((s) => (
            <StatementTable key={s.kind} statement={s} />
          ))}
          {report.checks.length > 0 ? (
            <section className="space-y-1">
              <h2 className="text-lg font-semibold">Checks</h2>
              <ul className="space-y-2">
                {report.checks.map((c) => (
                  <CheckBadge key={c.name} check={c} />
                ))}
              </ul>
            </section>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
