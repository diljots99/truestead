"use client";

import { useEffect, useState } from "react";

import { Money } from "@/components/Money";
import { Tabs } from "@/components/ui/Tabs";
import { f05, inr } from "@/lib/f05";

export interface UpiSummary {
  outflow: string;
  inflow: string;
  net: string;
  own_transfers: string;
  people: string;
  merchants: string;
}

export interface UpiRow {
  key: string;
  label: string;
  outflow: string;
  inflow: string;
  count: number;
}

export const UPI_VIEWS = [
  { id: "payee", label: "By payee" },
  { id: "vpa", label: "By UPI ID" },
  { id: "category", label: "By category" },
  { id: "account", label: "By account" },
];

function UpiTable({ by, initial, from, to }: { by: string; initial: UpiRow[] | null; from: string; to: string }) {
  const [list, setList] = useState<UpiRow[] | null>(initial);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initial !== null) return;
    let live = true;
    void f05<{ results: UpiRow[] }>("GET", `/upi/breakdown?by=${by}&from=${from}&to=${to}`).then((result) => {
      if (!live) return;
      if (result.ok) setList(result.data.results);
      else setError(result.message);
    });
    return () => {
      live = false;
    };
  }, [by, from, to, initial]);

  if (error) {
    return (
      <p role="alert" className="text-sm text-danger-fg">
        {error}
      </p>
    );
  }
  if (!list) return <p className="text-fg-secondary">Loading…</p>;
  if (list.length === 0) return <p className="text-fg-secondary">No UPI payments in this period.</p>;
  return (
    <table className="w-full text-left text-sm">
      <caption className="sr-only">UPI spending {UPI_VIEWS.find((v) => v.id === by)?.label.toLowerCase()}</caption>
      <thead>
        <tr>
          <th scope="col">Name</th>
          <th scope="col">Paid out</th>
          <th scope="col">Received</th>
          <th scope="col">Payments</th>
        </tr>
      </thead>
      <tbody>
        {list.map((r) => (
          <tr key={r.key + r.label}>
            <th scope="row" className="font-normal">
              {r.label || "Not categorised"}
            </th>
            <td>
              <Money value={inr(r.outflow)} flow="out" />
            </td>
            <td>
              <Money value={inr(r.inflow)} flow="in" />
            </td>
            <td>{r.count}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** UPI at a glance: totals, people versus merchants, and a table you can group four ways. */
export function UpiBreakdown({ summary, initial, from, to }: { summary: UpiSummary; initial: UpiRow[]; from: string; to: string }) {
  return (
    <div className="space-y-6">
      <dl className="grid gap-3 sm:grid-cols-3">
        {(
          [
            ["Paid out", summary.outflow],
            ["Received", summary.inflow],
            ["Net", summary.net],
            ["Merchants", summary.merchants],
            ["People", summary.people],
            ["Between your own accounts", summary.own_transfers],
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="rounded-card border border-line-subtle bg-surface p-3">
            <dt className="text-sm text-fg-secondary">{label}</dt>
            <dd>
              <Money value={inr(value)} />
            </dd>
          </div>
        ))}
      </dl>
      <Tabs
        label="Group UPI spending"
        tabs={UPI_VIEWS}
        render={(id) => <UpiTable key={id} by={id} initial={id === "payee" ? initial : null} from={from} to={to} />}
      />
    </div>
  );
}
