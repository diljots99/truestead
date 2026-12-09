"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { journalDifference, parseAmountInput } from "@/lib/format/money";

import type { AccountOption } from "./RecordForm";

interface Row {
  account: string;
  debit: string;
  credit: string;
}

const BLANK: Row = { account: "", debit: "", credit: "" };

/** Post debit and credit lines directly (F01 US7). A line has one side: debit or credit, never both. */
export function JournalEditor({ accounts, today }: { accounts: AccountOption[]; today: string }) {
  const router = useRouter();
  const [rows, setRows] = useState<Row[]>([{ ...BLANK }, { ...BLANK }]);
  const [adjustment, setAdjustment] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  const difference = journalDifference(rows);
  const bothSides = rows.findIndex((r) => r.debit.trim() && r.credit.trim());
  const typed = rows.some((r) => r.debit.trim() || r.credit.trim());

  function change(index: number, patch: Partial<Row>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  async function submit(form: HTMLFormElement, post: boolean) {
    if (bothSides >= 0) {
      setProblem(`Line ${bothSides + 1} has both a debit and a credit. Put them on separate lines.`);
      return;
    }
    const data = new FormData(form);
    const lines = rows
      .map((row, index) => ({ row, index }))
      .filter(({ row }) => row.debit.trim() || row.credit.trim());
    const bad = lines.find(({ row }) => !parseAmountInput(row.debit.trim() || row.credit));
    if (bad) {
      setProblem(`Line ${bad.index + 1} needs an amount like 500 or 1,250.50.`);
      return;
    }
    const missing = lines.find(({ row }) => !row.account);
    if (missing) {
      setProblem(`Choose an account for line ${missing.index + 1}.`);
      return;
    }
    setBusy(true);
    setProblem(null);
    const { data: entry, error } = await api.POST("/entries", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind: adjustment ? "adjustment" : "journal",
        date: String(data.get("date")),
        description: String(data.get("description")),
        reason: String(data.get("reason") ?? ""),
        post,
        lines: lines.map(({ row }) => ({
          account_id: row.account,
          side: row.debit.trim() ? ("D" as const) : ("C" as const),
          amount: { amount: parseAmountInput(row.debit.trim() || row.credit) as string, currency: "INR" }, // checked above
        })),
      },
    });
    setBusy(false);
    if (error || !entry) {
      setProblem(problemText(error, "Couldn't record this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/entries/${entry.id}`);
  }

  const balanced = typed && difference === "0.00";
  const owing = difference.startsWith("-") ? difference.slice(1) : difference;
  return (
    <form
      className="max-w-content space-y-5"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget, true);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not recorded" live>
          {problem}
        </Alert>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="journal-date" className="block text-sm font-medium">
            Date
          </label>
          <input
            id="journal-date"
            name="date"
            type="date"
            defaultValue={today}
            max={today}
            className={FIELD}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="journal-description" className="block text-sm font-medium">
            Description
          </label>
          <input id="journal-description" name="description" required maxLength={500} className={FIELD} />
        </div>
      </div>

      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={adjustment} onChange={(e) => setAdjustment(e.target.checked)} />
        This is an adjustment (a fee found later, a write-off)
      </label>
      {adjustment ? (
        <div className="space-y-1">
          <label htmlFor="journal-reason" className="block text-sm font-medium">
            Why are you adjusting?
          </label>
          <input id="journal-reason" name="reason" maxLength={1000} className={FIELD} />
        </div>
      ) : null}

      <table className="w-full text-sm">
        <caption className="sr-only">Journal lines</caption>
        <thead className="text-left text-fg-secondary">
          <tr>
            <th scope="col" className="p-2 font-medium">
              Account
            </th>
            <th scope="col" className="p-2 text-right font-medium">
              Debit
            </th>
            <th scope="col" className="p-2 text-right font-medium">
              Credit
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index} className="border-t border-line-subtle">
              <td className="p-2">
                <select
                  aria-label={`Line ${index + 1} account`}
                  value={row.account}
                  onChange={(e) => change(index, { account: e.target.value })}
                  className={FIELD}
                >
                  <option value="">Choose an account</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </td>
              <td className="p-2">
                <input
                  aria-label={`Line ${index + 1} debit`}
                  inputMode="decimal"
                  autoComplete="off"
                  value={row.debit}
                  onChange={(e) => change(index, { debit: e.target.value })}
                  className={`${FIELD} tabular text-right`}
                />
              </td>
              <td className="p-2">
                <input
                  aria-label={`Line ${index + 1} credit`}
                  inputMode="decimal"
                  autoComplete="off"
                  value={row.credit}
                  onChange={(e) => change(index, { credit: e.target.value })}
                  className={`${FIELD} tabular text-right`}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p role="status" className="text-sm">
        {!typed ? (
          "Add amounts to see whether debits and credits match."
        ) : balanced ? (
          "Debits and credits match."
        ) : (
          <>
            Off by <Money value={{ amount: owing, currency: "INR" }} />:{" "}
            {difference.startsWith("-") ? "credits are higher." : "debits are higher."}
          </>
        )}
      </p>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => setRows((r) => [...r, { ...BLANK }])}
          className={BUTTON_SECONDARY}
        >
          Add a line
        </button>
        <button
          type="submit"
          disabled={busy || !balanced}
          aria-busy={busy || undefined}
          className={BUTTON_PRIMARY}
        >
          {busy ? "Recording…" : "Post entry"}
        </button>
        <button
          type="button"
          disabled={busy || !typed}
          onClick={(e) => void submit(e.currentTarget.form as HTMLFormElement, false)}
          className={BUTTON_SECONDARY}
        >
          Save as draft
        </button>
      </div>
    </form>
  );
}
