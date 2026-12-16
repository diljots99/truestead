"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { type Person } from "@/components/obligations/ObligationForm";
import { FormProblem } from "@/components/obligations/Problem";
import { SubscriptionAnswers } from "@/components/obligations/SubscriptionAnswers";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { FIELD } from "@/components/ui/field";
import { SectionCard, StatGrid } from "@/components/ui/Page";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import type { SubscriptionItem, SubscriptionList } from "@/lib/obligations";
import { useSend } from "@/lib/useSend";

const STATUS: Record<string, string> = { trial: "On trial", active: "Active", paused: "Paused", cancelled: "Cancelled" };
const SCHEDULES: [string, string][] = [
  ["monthly", "Every month"],
  ["quarterly", "Every 3 months"],
  ["half_yearly", "Every 6 months"],
  ["yearly", "Every year"],
];

/** The prototype's Subscriptions: cost per year, one table with "Cancelled it", and the add form. */
export function SubscriptionsList({
  data,
  people,
  today,
}: {
  data: SubscriptionList;
  people: Person[];
  today: string;
}) {
  const { send, problem } = useSend();
  const [provider, setProvider] = useState("");
  const [price, setPrice] = useState("");
  const [renews, setRenews] = useState("");
  const [schedule, setSchedule] = useState("monthly");
  const [who, setWho] = useState(people[0]?.id ?? "");

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const amount = { amount: price.replace(/,/g, ""), currency: "INR" };
    const saved = await send("POST", "/subscriptions", {
      provider,
      price: amount,
      status: "active",
      terms: {
        effective_from: renews,
        amount,
        amount_is_fixed: true,
        schedule_kind: schedule,
        anchor_date: renews,
        payment_method: "manual",
        responsible_person_id: who,
      },
    });
    if (saved) {
      setProvider("");
      setPrice("");
      setRenews("");
    }
  }

  const columns: Column<SubscriptionItem>[] = [
    {
      key: "service",
      header: "Service",
      render: (s) => (
        <span>
          {s.provider}
          {s.plan ? <span className="block text-xs text-fg-secondary">{s.plan}</span> : null}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (s) => (
        <div className="space-y-1">
          <span>{STATUS[s.status] ?? "Unknown"}</span>
          <SubscriptionAnswers subscription={s} />
        </div>
      ),
    },
    { key: "price", header: "Price", numeric: true, render: (s) => <Money value={s.price} /> },
    { key: "year", header: "Per year", numeric: true, render: (s) => <Money value={s.annualised_cost} /> },
    { key: "next", header: "Next renewal", render: (s) => (s.next_renewal ? displayDate(s.next_renewal) : "Unknown") },
    {
      key: "action",
      header: "Action",
      render: (s) =>
        s.status === "cancelled" ? (
          <span className="text-fg-secondary">Cancelled</span>
        ) : (
          <Button
            variant="secondary"
            size="compact"
            onClick={() => void send("PATCH", `/subscriptions/${s.id}`, { status: "cancelled", cancelled_on: today })}
          >
            Cancelled it<span className="sr-only">: {s.provider}</span>
          </Button>
        ),
    },
  ];

  const field = "grid gap-1 text-sm font-medium";
  return (
    <div className="space-y-4">
      <StatGrid items={[{ title: "Per year", value: <Money value={data.yearly_total} /> }]} />
      <FormProblem text={problem} />
      {data.items.length === 0 ? (
        <EmptyState title="No subscriptions yet" body="Add a service you pay for again and again." />
      ) : (
        <DataTable caption="Subscriptions" columns={columns} rows={data.items} rowKey={(s) => s.id} />
      )}
      <SectionCard title="Add a subscription">
        <form onSubmit={(e) => void add(e)} className="flex flex-wrap items-end gap-3">
          <label className={field}>
            Service
            <input className={FIELD} value={provider} onChange={(e) => setProvider(e.target.value)} required />
          </label>
          <label className={field}>
            Price (₹)
            <input className={FIELD} inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} required />
          </label>
          <label className={field}>
            Renews
            <input className={FIELD} type="date" value={renews} onChange={(e) => setRenews(e.target.value)} required />
          </label>
          <label className={field}>
            How often
            <select className={FIELD} value={schedule} onChange={(e) => setSchedule(e.target.value)}>
              {SCHEDULES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className={field}>
            Who pays it
            <select className={FIELD} value={who} onChange={(e) => setWho(e.target.value)}>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <Button type="submit">Add a subscription</Button>
        </form>
      </SectionCard>
    </div>
  );
}
