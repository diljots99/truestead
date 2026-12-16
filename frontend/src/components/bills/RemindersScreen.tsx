"use client";

import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { FIELD } from "@/components/ui/field";
import { SectionCard } from "@/components/ui/Page";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import { ALERT_TYPE_WORDS, CHANNEL_WORDS, DELIVERY_WORDS, type DeliveryRow } from "@/lib/obligations";
import { parseDays, useSend } from "@/lib/useSend";

const when = (at: string) => `${displayDate(at.slice(0, 10))} ${at.slice(11, 16)}`.trim();

/** What was sent, as the prototype's table: when, what, where and the result. */
export function SentTable({ rows }: { rows: DeliveryRow[] }) {
  if (rows.length === 0) return <EmptyState title="Nothing sent yet" body="Reminders show here once they go out." />;
  const columns: Column<DeliveryRow & { key: string }>[] = [
    { key: "when", header: "When", render: (r) => when(r.at) },
    { key: "what", header: "What", render: (r) => r.preview || (ALERT_TYPE_WORDS[r.alert_type] ?? "Alert") },
    { key: "where", header: "Where", render: (r) => CHANNEL_WORDS[r.channel] ?? r.channel },
    { key: "result", header: "Result", render: (r) => DELIVERY_WORDS[r.status] ?? "Unknown" },
  ];
  return (
    <DataTable
      caption="Reminders sent, newest first"
      columns={columns}
      rows={rows.map((r, i) => ({ ...r, key: `${r.alert_id}-${r.channel}-${i}` }))}
      rowKey={(r) => r.key}
    />
  );
}

export interface BudgetWarn {
  id: string;
  warn_percent: number;
}

/** The prototype's one reminder form: days before and after, budget alert level and email. */
export function ReminderSettings({
  before,
  after,
  budgets,
  email,
}: {
  before: number[];
  after: number[];
  budgets: BudgetWarn[];
  email: boolean;
}) {
  const { send, problem } = useSend();
  const levels = [...new Set(budgets.map((b) => b.warn_percent))];
  const [early, setEarly] = useState(before.join(", "));
  const [late, setLate] = useState(after.join(", "));
  const [level, setLevel] = useState(levels.length === 1 ? String(levels[0]) : "");
  const [mail, setMail] = useState(email);
  const [done, setDone] = useState(false);
  const [wrong, setWrong] = useState<string | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setDone(false);
    setWrong(null);
    const percent = level.trim() === "" ? null : Number(level);
    if (percent !== null && !(Number.isInteger(percent) && percent >= 1 && percent <= 100)) {
      setWrong("Budget alert at must be a whole number from 1 to 100.");
      return;
    }
    const saved = await send("PUT", "/reminder-rules", {
      scope: "household",
      scope_ref: null,
      offsets_before: parseDays(early),
      overdue_offsets_after: parseDays(late).filter((d) => d >= 1),
    });
    if (!saved) return;
    for (const budget of budgets) {
      if (percent === null || budget.warn_percent === percent) continue;
      if (!(await send("PATCH", `/budgets/${budget.id}`, { warn_percent: percent }))) return;
    }
    if (mail !== email && !(await send("PATCH", "/me/channels/email", { enabled: mail }))) return;
    setDone(true);
  }

  const label = "grid gap-1 text-sm font-medium";
  return (
    <SectionCard title="When to remind you">
      <form onSubmit={(e) => void save(e)} className="max-w-sm space-y-3">
        <FormProblem text={wrong ?? problem} />
        <label className={label}>
          Days before it is due
          <input className={FIELD} value={early} onChange={(e) => setEarly(e.target.value)} />
        </label>
        <label className={label}>
          Days after, if it is missed
          <input className={FIELD} value={late} onChange={(e) => setLate(e.target.value)} />
        </label>
        <label className={label}>
          Budget alert at (%)
          <input
            className={FIELD}
            inputMode="numeric"
            value={level}
            disabled={budgets.length === 0}
            placeholder={budgets.length === 0 ? "No budgets yet" : "Differs between budgets"}
            onChange={(e) => setLevel(e.target.value)}
          />
        </label>
        <label className="flex min-h-10 items-center gap-2 text-sm font-medium">
          <input type="checkbox" className="size-5" checked={mail} onChange={(e) => setMail(e.target.checked)} />
          Email me
        </label>
        <Button type="submit">Save</Button>
        {done ? (
          <p role="status" className="text-sm text-fg-secondary">
            Saved.
          </p>
        ) : null}
      </form>
    </SectionCard>
  );
}
