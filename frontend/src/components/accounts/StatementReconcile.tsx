"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable, StatGrid, StatusChip } from "@/components/ui/Page";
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
 * The prototype's Reconcile screen: the three figures, each line with its Tick, a missing entry, then
 * reconcile. Every figure comes from the server: this component does no money arithmetic (F02 US2).
 */
export function StatementReconcile({
  statement,
  lines,
  today,
}: {
  statement: StatementDetail;
  lines: Line[];
  today: string;
}) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [why, setWhy] = useState("");
  const [fee, setFee] = useState({ kind: "expense", date: statement.period_end, description: "", amount: "" });
  const key = useRef(newIdempotencyKey());

  const summary = statement.summary;
  const locked = statement.state === "reconciled";
  const inPeriod = lines.filter((l) => l.in_period);
  const nearby = lines.filter((l) => !l.in_period);
  const causes = (lineId: string) =>
    (summary?.likely_causes ?? [])
      .filter((c) => c.journal_line_id === lineId)
      .map((c) => CAUSE_TEXT[c.reason as string])
      .join("; ");

  async function send(work: () => Promise<{ error?: unknown }>, fallback: string): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    const { error } = await work();
    setBusy(false);
    if (error) {
      setProblem(problemText(error, fallback));
      return false;
    }
    router.refresh();
    return true;
  }

  async function mark(ids: string[], kind: "cleared" | "explained" | "none", explanation?: string) {
    const done = await send(
      () =>
        api.POST("/statements/{statementId}/cleared-marks", {
          params: { path: { statementId: statement.id } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {
            items: ids.map((id) => ({ journal_line_id: id, mark: kind, ...(explanation ? { reason: explanation } : {}) })),
          },
        }),
      "Couldn't change the ticks. Check your connection and try again.",
    );
    if (done) {
      setExplaining(null);
      setReason("");
    }
  }

  async function reconcile() {
    const done = await send(
      () =>
        api.POST("/statements/{statementId}/reconcile", {
          params: { path: { statementId: statement.id }, header: { "Idempotency-Key": key.current } },
          headers: { "X-CSRFToken": csrfToken() },
        }),
      "Couldn't reconcile. Check your connection and try again.",
    );
    if (done) key.current = newIdempotencyKey();
    else router.refresh();
  }

  async function reopen() {
    const done = await send(
      () =>
        api.POST("/statements/{statementId}/unreconcile", {
          params: { path: { statementId: statement.id } },
          headers: { "X-CSRFToken": csrfToken() },
          body: { reason: why },
        }),
      "Couldn't reopen it. Say why, then try again.",
    );
    if (done) setWhy("");
  }

  async function addMissing() {
    const amount = parseAmountInput(fee.amount);
    if (!amount || amount === "0.00") {
      setProblem("Enter the amount from the statement, like 240.");
      return;
    }
    const done = await send(
      () =>
        api.POST("/statements/{statementId}/missing-entry", {
          params: { path: { statementId: statement.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {
            kind: fee.kind as "expense",
            date: fee.date,
            description: fee.description,
            amount: { amount, currency: statement.closing_balance.currency },
            post: true,
          },
        }),
      "Couldn't add the entry. Check your connection and try again.",
    );
    if (done) {
      setFee({ ...fee, description: "", amount: "" });
      setAdding(false);
    }
  }

  function action(l: Line) {
    const name = `${l.description || "entry"} on ${displayDate(l.entry_date)}`;
    if (l.mark) {
      return (
        <span className="flex flex-wrap items-center gap-2">
          <StatusChip tone="success">{l.mark === "explained" ? `Explained: ${l.mark_reason}` : "Done"}</StatusChip>
          {!locked ? (
            <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void mark([l.journal_line_id], "none")}>
              Untick<span className="sr-only"> {name}</span>
            </button>
          ) : null}
        </span>
      );
    }
    if (locked) return null;
    return (
      <span className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void mark([l.journal_line_id], "cleared")}>
          Tick<span className="sr-only"> {name}</span>
        </button>
        {explaining === l.journal_line_id ? (
          <>
            <label className="sr-only" htmlFor={`why-${l.journal_line_id}`}>
              Why is this entry explained?
            </label>
            <input id={`why-${l.journal_line_id}`} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reversed pair" className={FIELD} />
            <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void mark([l.journal_line_id], "explained", reason)}>
              Save
            </button>
          </>
        ) : (
          <button type="button" className="text-sm text-fg-link underline" onClick={() => setExplaining(l.journal_line_id)}>
            Explain instead<span className="sr-only"> {name}</span>
          </button>
        )}
        <span className="text-sm text-fg-secondary">{causes(l.journal_line_id)}</span>
      </span>
    );
  }

  return (
    <div className="space-y-4">
      {problem ? (
        <Alert tone="danger" title="Not done" live>
          {problem}
        </Alert>
      ) : null}
      {statement.state === "broken" ? (
        <Alert tone="danger" title="Reconciliation broken">
          An entry was recorded or changed after this statement was reconciled. Tick the new entry, or fix it,
          then reconcile again.
          {statement.broken_by_entry_id ? (
            <>
              {" "}
              <a href={`/entries/${statement.broken_by_entry_id}`} className="underline">
                See the entry that caused it
              </a>
            </>
          ) : null}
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

      <StatGrid
        items={[
          { title: "Statement closing", value: <Money value={statement.closing_balance} /> },
          { title: "Records closing", value: <Money value={summary?.ledger_balance_at_end ?? null} />, note: `On ${displayDate(statement.period_end)}` },
          {
            title: "Difference",
            value: <Money value={summary?.difference ?? null} />,
            note: summary?.can_reconcile ? "Matches, and every entry is ticked" : `${summary?.unmarked_count ?? 0} not ticked`,
          },
        ]}
      />

      <ProtoTable
        caption={`Entries from ${displayDate(statement.period_start)} to ${displayDate(statement.period_end)}`}
        columns={[{ h: "Date" }, { h: "Description" }, { h: "Amount", num: true }, { h: "Action" }]}
        rows={inPeriod.map((l) => [
          displayDate(l.entry_date),
          l.description || "Entry",
          <Money key="m" value={l.amount} flow={l.direction === "in" ? "in" : "out"} />,
          <div key="a">{action(l)}</div>,
        ])}
        empty="No entries recorded in this period."
      />
      {nearby.length > 0 ? (
        <section aria-label="Just outside the period" className="space-y-1">
          <h2 className="text-base font-semibold">Just outside the period</h2>
          <p className="text-sm text-fg-secondary">These are dated near the edges and may belong on this statement.</p>
          <ul className="text-sm">
            {nearby.map((l) => (
              <li key={l.journal_line_id}>
                {displayDate(l.entry_date)}: {l.description || "Entry"} <Money value={l.amount} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {!locked ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={BUTTON_PRIMARY} aria-expanded={adding} onClick={() => setAdding(!adding)}>
            Add a missing entry
          </button>
          {inPeriod.some((l) => !l.mark) ? (
            <button
              type="button"
              disabled={busy}
              className={BUTTON_SECONDARY}
              onClick={() => void mark(inPeriod.filter((l) => !l.mark).map((l) => l.journal_line_id), "cleared")}
            >
              Tick every entry
            </button>
          ) : null}
        </div>
      ) : null}
      {adding && !locked ? (
        <form
          noValidate
          aria-label="Add a missing entry"
          className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4"
          onSubmit={(e) => {
            e.preventDefault();
            void addMissing();
          }}
        >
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
            <input id="fee-date" type="date" max={today} value={fee.date} onChange={(e) => setFee({ ...fee, date: e.target.value })} className={FIELD} />
          </div>
          <div className="space-y-1">
            <label htmlFor="fee-desc" className="block text-sm font-medium">
              Description
            </label>
            <input id="fee-desc" value={fee.description} onChange={(e) => setFee({ ...fee, description: e.target.value })} className={FIELD} />
          </div>
          <div className="space-y-1">
            <label htmlFor="fee-amount" className="block text-sm font-medium">
              Amount
            </label>
            <input id="fee-amount" inputMode="decimal" value={fee.amount} onChange={(e) => setFee({ ...fee, amount: e.target.value })} className={`${FIELD} tabular text-right`} />
          </div>
          <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
            Add
          </button>
        </form>
      ) : null}

      <form
        noValidate
        aria-label="Reconcile"
        className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void (locked ? reopen() : reconcile());
        }}
      >
        {locked ? (
          <div className="space-y-1">
            <label htmlFor="reopen-why" className="block text-sm font-medium">
              Why reopen it?
            </label>
            <input id="reopen-why" value={why} onChange={(e) => setWhy(e.target.value)} className={FIELD} />
          </div>
        ) : (
          <div className="space-y-1">
            <label htmlFor="rec-note" className="block text-sm font-medium">
              Note (optional)
            </label>
            <input id="rec-note" disabled aria-describedby="rec-note-help" className={FIELD} />
            <p id="rec-note-help" className="text-sm text-fg-muted">
              Notes are not stored yet.
            </p>
          </div>
        )}
        <button type="submit" disabled={busy || (!locked && !summary?.can_reconcile)} className={BUTTON_PRIMARY}>
          {locked ? "Reopen this statement" : "Reconcile"}
        </button>
      </form>
    </div>
  );
}
