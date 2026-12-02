"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { call } from "@/lib/imports";

const ROLES = [
  ["date", "Date"],
  ["description", "Description"],
  ["debit", "Money out (debit)"],
  ["credit", "Money in (credit)"],
  ["amount", "Amount (one column)"],
  ["balance", "Balance"],
  ["reference", "Reference"],
] as const;

const STYLES = [
  ["separate_debit_credit", "Separate money out and money in columns"],
  ["signed_amount", "One amount column, minus for money out"],
  ["amount_with_drcr", "One amount column with Dr or Cr"],
] as const;

/** Tell Truestead which column is which, once (FR-007, US6). */
export function ColumnMapper({ importId, header, rows }: { importId: string; header: string[]; rows: string[][] }) {
  const router = useRouter();
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [dateFormat, setDateFormat] = useState("DD/MM/YYYY");
  const [style, setStyle] = useState<string>("separate_debit_credit");
  const [opening, setOpening] = useState("");
  const [closing, setClosing] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError(null);
    const body: Record<string, unknown> = {
      columns: Object.fromEntries(Object.entries(columns).filter(([, v]) => v)),
      date_format: dateFormat,
      amount_style: style,
    };
    if (opening) body.declared_opening = { amount: opening, currency: "INR" };
    if (closing) body.declared_closing = { amount: closing, currency: "INR" };
    const result = await call(`/imports/${importId}/mapping`, "POST", body);
    setBusy(false);
    if (!result.ok) setError(result.data.detail ?? "That mapping could not be saved.");
    else router.refresh();
  }

  return (
    <section aria-labelledby="map-title" className="space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <h2 id="map-title" className="text-lg font-semibold">
        Which column is which?
      </h2>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">The first rows of your spreadsheet</caption>
          <thead>
            <tr>
              {header.map((h, i) => (
                <th key={i} scope="col" className="pr-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 4).map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => (
                  <td key={j} className="pr-3 text-fg-secondary">{c}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {ROLES.map(([role, label]) => (
          <label key={role} className="text-sm">
            {label}
            <select className={FIELD} value={columns[role] ?? ""} onChange={(e) => setColumns({ ...columns, [role]: e.target.value })}>
              <option value="">Not in this file</option>
              {header.filter(Boolean).map((h) => (
                <option key={h} value={h}>{h}</option>
              ))}
            </select>
          </label>
        ))}
        <label className="text-sm">
          How dates are written
          <select className={FIELD} value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>
            {["DD/MM/YYYY", "DD-MM-YYYY", "DD-MMM-YYYY", "DD MMM YYYY", "YYYY-MM-DD", "DD/MM/YY"].map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          How amounts are shown
          <select className={FIELD} value={style} onChange={(e) => setStyle(e.target.value)}>
            {STYLES.map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </select>
        </label>
        {!columns.balance && (
          <>
            <label className="text-sm">
              Opening balance on the statement
              <input className={FIELD} inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value)} />
            </label>
            <label className="text-sm">
              Closing balance on the statement
              <input className={FIELD} inputMode="decimal" value={closing} onChange={(e) => setClosing(e.target.value)} />
            </label>
          </>
        )}
      </div>
      <button type="button" className={BUTTON_PRIMARY} disabled={busy || !columns.date || !columns.description} onClick={() => void save()}>
        Save this mapping and read the file
      </button>
      {error && (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </section>
  );
}
