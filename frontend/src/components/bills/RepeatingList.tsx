"use client";

import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import { KIND_WORDS, type ObligationItem, scheduleWords } from "@/lib/obligations";
import { useSend } from "@/lib/useSend";

export interface RepeatingRow extends ObligationItem {
  nextDue: string | null;
  who: string;
}

/** The prototype's repeating bills: who, what kind, how much and when next, with End on each. */
export function RepeatingList({ rows, today }: { rows: RepeatingRow[]; today: string }) {
  const { send, problem } = useSend();
  const columns: Column<RepeatingRow>[] = [
    { key: "payee", header: "Who is it paid to", render: (r) => r.payee_label },
    { key: "kind", header: "What kind", render: (r) => KIND_WORDS[r.kind] ?? "Other" },
    {
      key: "amount",
      header: "Amount",
      numeric: true,
      render: (r) => {
        const terms = r.terms?.at(-1);
        return terms?.amount && terms.amount_is_fixed ? <Money value={terms.amount} /> : "Changes each time";
      },
    },
    {
      key: "often",
      header: "How often",
      render: (r) => {
        const terms = r.terms?.at(-1);
        return terms ? scheduleWords(terms.schedule_kind, terms.interval_n) : "Unknown";
      },
    },
    { key: "next", header: "Next due", render: (r) => (r.nextDue ? displayDate(r.nextDue) : "None planned") },
    { key: "who", header: "Who pays it", render: (r) => r.who },
    {
      key: "action",
      header: "Action",
      render: (r) => {
        if (r.owned_by_other_feature) return <span className="text-fg-secondary">Managed in its own section</span>;
        if (r.state !== "active") return <span className="text-fg-secondary">Ended</span>;
        return (
          <Button
            variant="secondary"
            size="compact"
            onClick={() => void send("POST", `/obligations/${r.id}/end`, { ended_on: today })}
          >
            End<span className="sr-only"> {r.payee_label}</span>
          </Button>
        );
      },
    },
  ];
  if (rows.length === 0) {
    return <EmptyState title="No repeating bills" body="Add rent you pay, fees, premiums or maintenance below." />;
  }
  return (
    <div className="space-y-2">
      <FormProblem text={problem} />
      <DataTable caption="Bills that come again" columns={columns} rows={rows} rowKey={(r) => r.id} />
    </div>
  );
}
