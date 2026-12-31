"use client";

import Decimal from "decimal.js";
import Link from "next/link";
import { useState } from "react";

import { inr, periodWords } from "@/components/bills/billWords";
import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { howWords, stateWords } from "@/components/payments/PaymentsList";
import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { LinkButton, PageHeader, SectionCard, StatGrid } from "@/components/ui/Page";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import type { BillPayment, UpcomingItem } from "@/lib/obligations";
import { useSend } from "@/lib/useSend";

type Line = BillPayment["bills"][number];

/** One payment: its figures, the bills it covered, and what can be done with it. */
export function PaymentView({ payment: p, open }: { payment: BillPayment; open: UpcomingItem[] }) {
  const { send, problem } = useSend();
  const [applying, setApplying] = useState(false);
  const spare = new Decimal(p.not_applied.amount);
  const count = `${p.bills.length} ${p.bills.length === 1 ? "bill" : "bills"}`;

  const columns: Column<Line>[] = [
    {
      key: "bill",
      header: "Bill",
      render: (b) => (
        <Link href={`/occurrences/${b.occurrence_id}`} className="text-fg-link underline">
          {b.payee_label}
        </Link>
      ),
    },
    { key: "period", header: "Period", render: (b) => periodWords(b.period_start, b.period_end) },
    { key: "amount", header: "Bill amount", numeric: true, render: (b) => <Money value={b.bill_amount} /> },
    { key: "applied", header: "Applied", numeric: true, render: (b) => <Money value={b.applied} /> },
    { key: "status", header: "Bill status", render: (b) => <StatusBadge status={b.status} /> },
  ];

  return (
    <div className="space-y-4">
      <p>
        <Link href="/payments" className="text-sm text-fg-link underline">
          ← Payments
        </Link>
      </p>
      <PageHeader
        title={`Payment of ${inr(p.total.amount)}`}
        description={`${displayDate(p.date)} · ${howWords(p)} from ${p.account_label}`}
      />
      <StatGrid
        items={[
          { title: "Paid", value: <Money value={p.total} /> },
          { title: "Applied to bills", value: <Money value={p.applied} />, note: count },
          { title: "Not yet applied", value: <Money value={p.not_applied} /> },
          { title: "State", value: stateWords(p) },
        ]}
      />
      <SectionCard title="Bills this payment covered">
        <DataTable caption="Bills this payment covered" columns={columns} rows={p.bills} rowKey={(b) => b.match_id} />
      </SectionCard>
      <FormProblem text={problem} />
      <div className="flex flex-wrap gap-2">
        <LinkButton href={`/entries/${p.entry_id}`}>See the bank line</LinkButton>
        {p.state === "active" && spare.gt(0) ? (
          <Button variant="secondary" onClick={() => setApplying(!applying)}>
            Apply the rest to a bill
          </Button>
        ) : null}
        {p.state === "active" ? (
          <Button variant="secondary" onClick={() => void send("POST", `/bill-payments/${p.id}/reverse`)}>
            Reverse this payment
          </Button>
        ) : null}
      </div>
      {applying && p.state === "active" && spare.gt(0) ? <ApplyRest payment={p} open={open} /> : null}
    </div>
  );
}

/** Put some of the money not yet applied against one more open bill. */
function ApplyRest({ payment: p, open }: { payment: BillPayment; open: UpcomingItem[] }) {
  const { send, problem } = useSend();
  const choices = open.filter((i) => i.amount && !p.bills.some((b) => b.occurrence_id === i.id));
  const [bill, setBill] = useState(choices[0]?.id ?? "");
  if (choices.length === 0) return <p className="text-fg-secondary">No other bill is waiting.</p>;
  const chosen = choices.find((c) => c.id === bill) ?? choices[0];
  const amount = Decimal.min(p.not_applied.amount, (chosen.remainder ?? chosen.amount!).amount).toFixed(2);
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void send("POST", `/occurrences/${chosen.id}/matches`, {
          entry_id: p.entry_id,
          line_id: p.id,
          amount: { amount, currency: "INR" },
        });
      }}
    >
      <FormProblem text={problem} />
      <label className="grid gap-1 text-sm font-medium">
        Which bill
        <select className={FIELD} value={chosen.id} onChange={(e) => setBill(e.target.value)}>
          {choices.map((c) => (
            <option key={c.id} value={c.id}>
              {c.payee_label}, due {displayDate(c.due_date)}
            </option>
          ))}
        </select>
      </label>
      <Button type="submit">Apply {inr(amount)}</Button>
    </form>
  );
}
