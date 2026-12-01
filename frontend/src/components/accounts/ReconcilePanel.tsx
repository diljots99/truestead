"use client";

import { BadgeCheck, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { parseAmountInput } from "@/lib/format/money";

type StatementDetail = components["schemas"]["StatementDetail"];
type Line = components["schemas"]["ReconcileLine"];

const CAUSE_TEXT: Record<string, string> = {
  unmarked_in_period: "Not ticked yet",
  near_start_boundary: "Dated close to the start of the statement",
  near_end_boundary: "Dated close to the end of the statement",
  amount_equals_difference: "The same amount as the difference",
};

/**
 * Tick the ledger's entries against a statement, see the difference and where to look, add an entry
 * the statement has but the ledger doesn't, and reconcile. Every figure comes from the server: this
 * component does no money arithmetic (F02 US2).
 */
export function ReconcilePanel({
  statement,
  lines,
  accountId,
  today,
}: {
  statement: StatementDetail;
  lines: Line[];
  accountId: string;
  today: string;
}) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [unreconcileReason, setUnreconcileReason] = useState("");
  const [fee, setFee] = useState({ kind: "expense", date: statement.period_end, description: "", amount: "" });
  const key = useRef(newIdempotencyKey());

  const summary = statement.summary;
  const locked = statement.state === "reconciled";
  const inPeriod = lines.filter((l) => l.in_period);
  const nearby = lines.filter((l) => !l.in_period);
  const causeText = (lineId: string) =>
    (summary?.likely_causes ?? [])
      .filter((c) => c.journal_line_id === lineId)
      .map((c) => CAUSE_TEXT[c.reason as string])
      .join("; ");

  async function mark(ids: string[], kind: "cleared" | "explained" | "none", why?: string) {
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/statements/{statementId}/cleared-marks", {
      params: { path: { statementId: statement.id } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { items: ids.map((id) => ({ journal_line_id: id, mark: kind, ...(why ? { reason: why } : {}) })) },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't change the ticks. Check your connection and try again."));
      return;
    }
    setExplaining(null);
    setReason("");
    router.refresh();
  }

  async function run(path: "reconcile" | "unreconcile") {
    setBusy(true);
    setProblem(null);
    const params = { path: { statementId: statement.id }, header: { "Idempotency-Key": key.current } };
    const result =
      path === "reconcile"
        ? await api.POST("/statements/{statementId}/reconcile", { params, headers: { "X-CSRFToken": csrfToken() } })
        : await api.POST("/statements/{statementId}/unreconcile", {
            params: { path: params.path },
            headers: { "X-CSRFToken": csrfToken() },
            body: { reason: unreconcileReason },
          });
    setBusy(false);
    if (!result.error) {
      key.current = newIdempotencyKey();
      setUnreconcileReason("");
    } else {
      setProblem(problemText(result.error, "Couldn't do that. Check your connection and try again."));
    }
    router.refresh();
  }

  async function addMissing() {
    const amount = parseAmountInput(fee.amount);
    if (!amount || amount === "0.00") {
      setProblem("Enter the amount from the statement, like 240.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/statements/{statementId}/missing-entry", {
      params: { path: { statementId: statement.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind: fee.kind as "expense",
        date: fee.date,
        description: fee.description,
        amount: { amount, currency: statement.closing_balance.currency },
        post: true,
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't add the entry. Check your connection and try again."));
      return;
    }
    setFee({ ...fee, description: "", amount: "" });
    router.refresh();
  }

  return (
    <div className="space-y-6">
      {problem ? (
        <Alert tone="danger" title="Not done" live>
          {problem}
        </Alert>
      ) : null}
      {statement.state === "broken" ? (
        <Alert tone="danger" title="Reconciliation broken">
          An entry was recorded or changed after this statement was reconciled.{" "}
          {statement.broken_by_entry_id ? (
            <Link href={`/entries/${statement.broken_by_entry_id}`} className="underline">
              See the entry that caused it
            </Link>
          ) : (
            "The ledger balance no longer matches."
          )}
          . Tick the new entry (or fix it), then reconcile again.
        </Alert>
      ) : null}
      {statement.chain_gap ? (
        <Alert tone="warning" title="This statement doesn't start where the last one ended">
          It opens <Money value={statement.chain_gap} /> away from the previous statement&apos;s closing balance.
        </Alert>
      ) : null}
      {statement.date_gap_days ? (
        <Alert tone="warning" title="Days are missing before this statement">
          {statement.date_gap_days} day(s) between the previous statement and this one aren&apos;t covered.
        </Alert>
      ) : null}

      <section aria-labelledby="summary-heading" className="grid gap-4 rounded-card border border-line-subtle bg-surface p-4 sm:grid-cols-3">
        <h2 id="summary-heading" className="sr-only">
          Statement summary
        </h2>
        <div>
          <p className="text-sm text-fg-secondary">Statement closing balance</p>
          <p className="text-xl">
            <Money value={statement.closing_balance} />
          </p>
        </div>
        <div>
          <p className="text-sm text-fg-secondary">Ledger balance on {displayDate(statement.period_end)}</p>
          <p className="text-xl">
            <Money value={summary?.ledger_balance_at_end ?? null} />
          </p>
        </div>
        <div>
          <p className="text-sm text-fg-secondary">Difference</p>
          <p className="text-xl">
            <Money value={summary?.difference ?? null} />
          </p>
          <p role="status" className="flex items-center gap-1 text-sm">
            {summary?.can_reconcile ? (
              <>
                <BadgeCheck aria-hidden="true" className="size-4" /> Matches, and every entry is ticked
              </>
            ) : (
              <>
                <TriangleAlert aria-hidden="true" className="size-4" /> {summary?.unmarked_count ?? 0} not ticked
              </>
            )}
          </p>
        </div>
      </section>

      <section aria-labelledby="lines-heading" className="space-y-2">
        <h2 id="lines-heading" className="text-lg font-semibold">
          Entries from {displayDate(statement.period_start)} to {displayDate(statement.period_end)}
        </h2>
        {inPeriod.length === 0 ? (
          <p className="text-fg-secondary">No entries recorded in this period.</p>
        ) : (
          <>
            {!locked ? (
              <div className="flex gap-2">
                <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void mark(inPeriod.filter((l) => !l.mark).map((l) => l.journal_line_id), "cleared")}>
                  Tick every entry
                </button>
                <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void mark(inPeriod.filter((l) => l.mark).map((l) => l.journal_line_id), "none")}>
                  Clear all ticks
                </button>
              </div>
            ) : null}
            <table className="w-full text-sm">
              <caption className="sr-only">Entries in the statement period</caption>
              <thead className="bg-surface-sunken text-left text-fg-secondary">
                <tr>
                  <th scope="col" className="p-2 font-medium">Ticked</th>
                  <th scope="col" className="p-2 font-medium">Date</th>
                  <th scope="col" className="p-2 font-medium">Description</th>
                  <th scope="col" className="p-2 text-right font-medium">Amount</th>
                  <th scope="col" className="p-2 font-medium">Notes</th>
                </tr>
              </thead>
              <tbody>
                {inPeriod.map((l) => (
                  <tr key={l.journal_line_id} className="border-t border-line-subtle">
                    <td className="p-2">
                      <input
                        type="checkbox"
                        aria-label={`Tick ${l.description || "entry"} on ${displayDate(l.entry_date)}`}
                        checked={Boolean(l.mark)}
                        disabled={busy || locked}
                        onChange={(e) => void mark([l.journal_line_id], e.target.checked ? "cleared" : "none")}
                      />
                    </td>
                    <td className="p-2">{displayDate(l.entry_date)}</td>
                    <td className="p-2">{l.description || "Entry"}</td>
                    <td className="p-2 text-right">
                      <Money value={l.amount} flow={l.direction === "in" ? "in" : "out"} />
                    </td>
                    <td className="p-2 text-fg-secondary">
                      {l.mark === "explained" ? `Explained: ${l.mark_reason}` : null}
                      {!l.mark ? causeText(l.journal_line_id) : null}
                      {!locked && explaining !== l.journal_line_id && !l.mark ? (
                        <button type="button" className="ml-2 underline" onClick={() => setExplaining(l.journal_line_id)}>
                          Explain instead
                        </button>
                      ) : null}
                      {explaining === l.journal_line_id ? (
                        <span className="ml-2 inline-flex items-center gap-2">
                          <label className="sr-only" htmlFor={`why-${l.journal_line_id}`}>
                            Why is this entry explained?
                          </label>
                          <input id={`why-${l.journal_line_id}`} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reversed pair" className={FIELD} />
                          <button type="button" className={BUTTON_SECONDARY} onClick={() => void mark([l.journal_line_id], "explained", reason)}>
                            Save
                          </button>
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
        {nearby.length > 0 ? (
          <div className="space-y-1">
            <h3 className="text-base font-semibold">Just outside the period</h3>
            <p className="text-sm text-fg-secondary">These are dated near the edges and may belong on this statement.</p>
            <ul className="text-sm">
              {nearby.map((l) => (
                <li key={l.journal_line_id}>
                  {displayDate(l.entry_date)}: {l.description || "Entry"} <Money value={l.amount} />
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>

      {!locked ? (
        <section aria-labelledby="missing-heading" className="space-y-3">
          <h2 id="missing-heading" className="text-lg font-semibold">
            Add an entry the statement has but the ledger doesn&apos;t
          </h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <label htmlFor="fee-kind" className="block text-sm font-medium">
                It was
              </label>
              <select id="fee-kind" value={fee.kind} onChange={(e) => setFee({ ...fee, kind: e.target.value })} className={FIELD}>
                <option value="expense">Money out</option>
                <option value="income">Money in</option>
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="fee-date" className="block text-sm font-medium">
                Date
              </label>
              <input id="fee-date" type="date" value={fee.date} max={today} onChange={(e) => setFee({ ...fee, date: e.target.value })} className={FIELD} />
            </div>
            <div className="space-y-1">
              <label htmlFor="fee-desc" className="block text-sm font-medium">
                What it was
              </label>
              <input id="fee-desc" value={fee.description} onChange={(e) => setFee({ ...fee, description: e.target.value })} className={FIELD} />
            </div>
            <div className="space-y-1">
              <label htmlFor="fee-amount" className="block text-sm font-medium">
                Amount
              </label>
              <input id="fee-amount" inputMode="decimal" value={fee.amount} onChange={(e) => setFee({ ...fee, amount: e.target.value })} className={`${FIELD} tabular text-right`} />
            </div>
          </div>
          <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void addMissing()}>
            Add this entry
          </button>
        </section>
      ) : null}

      <div className="flex flex-wrap items-end gap-3 border-t border-line-subtle pt-4">
        {locked ? (
          <>
            <div className="space-y-1">
              <label htmlFor="unrec-why" className="block text-sm font-medium">
                Why reopen it?
              </label>
              <input id="unrec-why" value={unreconcileReason} onChange={(e) => setUnreconcileReason(e.target.value)} className={FIELD} />
            </div>
            <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void run("unreconcile")}>
              Reopen this statement
            </button>
          </>
        ) : (
          <button type="button" disabled={busy || !summary?.can_reconcile} className={BUTTON_PRIMARY} onClick={() => void run("reconcile")}>
            Reconcile
          </button>
        )}
        <Link href={`/accounts/${accountId}`} className="text-sm underline">
          Back to the account
        </Link>
      </div>
    </div>
  );
}
