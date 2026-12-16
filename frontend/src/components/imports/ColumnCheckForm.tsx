"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { call } from "@/lib/imports";

const STYLES = [
  ["separate_debit_credit", "Separate in and out"],
  ["signed_amount", "One signed column"],
  ["amount_with_drcr", "With CR or DR"],
] as const;

const DATE_FORMATS = ["DD/MM/YYYY", "DD-MM-YYYY", "DD-MMM-YYYY", "DD MMM YYYY", "YYYY-MM-DD", "DD/MM/YY"];

/** The prototype's "Read a new file": say which column is which, then check the file. */
export function ColumnCheckForm({ importId, header, rows }: { importId: string; header: string[]; rows: string[][] }) {
  const router = useRouter();
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [dateFormat, setDateFormat] = useState(DATE_FORMATS[0]);
  const [style, setStyle] = useState<string>(STYLES[0][0]);
  const [opening, setOpening] = useState("");
  const [closing, setClosing] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const amountRoles: [string, string][] =
    style === "separate_debit_credit"
      ? [
          ["debit", "Money out column"],
          ["credit", "Money in column"],
        ]
      : [["amount", "Amount column"]];
  const named = header.filter(Boolean);

  function select(role: string, label: string) {
    return (
      <div key={role} className="space-y-1">
        <label htmlFor={`col-${role}`} className="block text-sm font-medium">
          {label}
        </label>
        <select
          id={`col-${role}`}
          className={FIELD}
          value={columns[role] ?? ""}
          onChange={(e) => setColumns({ ...columns, [role]: e.target.value })}
        >
          <option value="">Not in this file</option>
          {named.map((h) => (
            <option key={h} value={h}>
              {h}
            </option>
          ))}
        </select>
      </div>
    );
  }

  async function save() {
    setBusy(true);
    setError(null);
    // Columns of an amount style that is no longer chosen are not sent.
    const used = ["date", "description", "balance", "reference", ...amountRoles.map(([r]) => r)];
    const body: Record<string, unknown> = {
      columns: Object.fromEntries(Object.entries(columns).filter(([role, v]) => v && used.includes(role))),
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
    <div className="space-y-4">
      <ProtoTable
        caption="The first rows of your file"
        columns={header.map((h, i) => ({ h: h || `Column ${i + 1}` }))}
        rows={rows.slice(0, 4)}
      />
      <form
        noValidate
        className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        {select("date", "Date column")}
        {select("description", "Description column")}
        <div className="space-y-1">
          <label htmlFor="date-format" className="block text-sm font-medium">
            How dates are written
          </label>
          <select id="date-format" className={FIELD} value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>
            {DATE_FORMATS.map((f) => (
              <option key={f} value={f}>
                {f.toLowerCase()}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="amount-style" className="block text-sm font-medium">
            How amounts are shown
          </label>
          <select id="amount-style" className={FIELD} value={style} onChange={(e) => setStyle(e.target.value)}>
            {STYLES.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </div>
        {amountRoles.map(([role, label]) => select(role, label))}
        {select("balance", "Balance column")}
        {select("reference", "Reference column (optional)")}
        {!columns.balance ? (
          <>
            <div className="space-y-1">
              <label htmlFor="opening" className="block text-sm font-medium">
                Opening balance on the statement
              </label>
              <input id="opening" className={FIELD} inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label htmlFor="closing" className="block text-sm font-medium">
                Closing balance on the statement
              </label>
              <input id="closing" className={FIELD} inputMode="decimal" value={closing} onChange={(e) => setClosing(e.target.value)} />
            </div>
          </>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-danger-fg">
            {error}
          </p>
        ) : null}
        <button type="submit" className={BUTTON_PRIMARY} disabled={busy || !columns.date || !columns.description}>
          Check this file
        </button>
      </form>
    </div>
  );
}
