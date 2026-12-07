"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/insurance/StatusBadge";
import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { type DueRow, inr, type Proposal } from "@/lib/insurance";
import { useSend } from "@/lib/useSend";

const WORDS: Record<string, string> = {
  paid: "Paid",
  upcoming: "Coming up",
  in_grace: "In grace period",
  may_have_lapsed: "May have lapsed",
  overdue: "Overdue",
  skipped: "Skipped",
};

function Due({ due }: { due: DueRow }) {
  const { send, problem } = useSend();
  const [found, setFound] = useState<Proposal[] | null>(null);

  async function look() {
    const response = await fetch(`/api/v1/insurance/premium-dues/${due.id}/proposals`, {
      credentials: "same-origin",
    });
    setFound(response.ok ? ((await response.json()) as Proposal[]) : []);
  }

  const open = due.status !== "paid" && due.status !== "skipped";
  return (
    <li className="rounded-control border border-line-subtle p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium">
          {displayDate(due.due_date)}
          {due.period_label ? `, ${due.period_label}` : ""}
        </p>
        <StatusBadge status={due.status} label={WORDS[due.status] ?? due.status} />
      </div>
      <p>
        <Money value={inr(due.amount)} /> due
        {due.grace_end_date ? `, grace period ends ${displayDate(due.grace_end_date)}` : ""}
      </p>
      <FormProblem text={problem} />
      {open ? (
        <button type="button" className={`${BUTTON_SECONDARY} mt-2`} onClick={() => void look()}>
          Find the payment
        </button>
      ) : null}
      {found !== null && found.length === 0 ? (
        <p className="mt-2 text-fg-secondary">No payment in your records looks like this one yet.</p>
      ) : null}
      {found?.map((p) => (
        <div key={p.entry_id} className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p>
            {displayDate(p.entry_date)}, {p.description}, <Money value={inr(p.amount)} />. {p.reason}.
          </p>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() =>
              void send("POST", `/insurance/premium-dues/${due.id}/payments`, { entry_id: p.entry_id })
            }
          >
            Match this payment
          </button>
        </div>
      ))}
    </li>
  );
}

/** The premiums of a policy. A premium counts as paid only when matched to a payment in your records. */
export function DueList({ dues }: { dues: DueRow[] }) {
  if (dues.length === 0) {
    return (
      <p className="text-fg-secondary">No premium schedule yet. Add one to see when payments fall due.</p>
    );
  }
  return (
    <ul className="space-y-2">
      {dues.map((d) => (
        <Due key={d.id} due={d} />
      ))}
    </ul>
  );
}
