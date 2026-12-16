"use client";

import Decimal from "decimal.js";
import Link from "next/link";
import { useState } from "react";

import { inr, periodWords, plusDays } from "@/components/bills/billWords";
import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ListFilterBar, type ListFilterValue } from "@/components/ui/ListFilterBar";
import { LinkButton, StatGrid } from "@/components/ui/Page";
import { Select } from "@/components/ui/Select";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import type { UpcomingItem } from "@/lib/obligations";

export type BillTab = "due" | "paid" | "all";

export interface BillRow extends UpcomingItem {
  property: string | null;
  /** False for bills another section manages (loans, cards): they are not paid from here. */
  payable: boolean;
}

const SETTLED = new Set(["paid", "paid_in_advance", "skipped", "waived", "cancelled"]);
const NOT_LINKED = "none";

const leftOf = (b: BillRow): Decimal | null =>
  SETTLED.has(b.status) ? new Decimal(0) : b.amount ? new Decimal((b.remainder ?? b.amount).amount) : null;
const total = (bills: BillRow[]) => bills.reduce((t, b) => t.plus(leftOf(b) ?? 0), new Decimal(0));
const canPay = (b: BillRow) => b.payable && leftOf(b)?.gt(0) === true;

/** The prototype's bill list: property filter, figures, pay-together bar and one table. */
export function BillList({ bills, tab, today }: { bills: BillRow[]; tab: BillTab; today: string }) {
  const [filter, setFilter] = useState<ListFilterValue>({ q: "", preset: "all", range: null });
  const [property, setProperty] = useState("");
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());

  const q = filter.q.trim().toLowerCase();
  const properties = [...new Set(bills.flatMap((b) => (b.property ? [b.property] : [])))].sort();
  const shown = bills
    .filter(
      (b) =>
        (!q || b.payee_label.toLowerCase().includes(q)) &&
        (!filter.range || (b.due_date >= filter.range.from && b.due_date <= filter.range.to)) &&
        (!property || (property === NOT_LINKED ? !b.property : b.property === property)),
    )
    .sort((a, b) =>
      tab === "paid" ? b.due_date.localeCompare(a.due_date) : a.due_date.localeCompare(b.due_date),
    );
  const chosen = bills.filter((b) => picked.has(b.id) && canPay(b));
  const week = plusDays(today, 7);

  function toggle(id: string) {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setPicked(next);
  }

  const columns: Column<BillRow>[] = [
    ...(tab === "due"
      ? [
          {
            key: "select",
            header: "Select",
            render: (b: BillRow) =>
              canPay(b) ? (
                <input
                  type="checkbox"
                  className="size-5"
                  checked={picked.has(b.id)}
                  onChange={() => toggle(b.id)}
                  aria-label={`Select ${b.payee_label}, ${inr(leftOf(b)!)}`}
                />
              ) : (
                <span className="text-fg-secondary">–</span>
              ),
          },
        ]
      : []),
    {
      key: "bill",
      header: "Bill",
      render: (b) => (
        <Link href={`/occurrences/${b.id}`} className="font-medium text-fg-link underline">
          {b.payee_label}
        </Link>
      ),
    },
    { key: "period", header: "Period", render: (b) => periodWords(b.period_start, b.period_end) },
    { key: "due", header: "Due", render: (b) => displayDate(b.due_date) },
    { key: "amount", header: "Amount", numeric: true, render: (b) => <Money value={b.amount} /> },
    {
      key: "left",
      header: "Left to pay",
      numeric: true,
      render: (b) => {
        const left = leftOf(b);
        return <Money value={left ? { amount: left.toFixed(2), currency: "INR" } : null} />;
      },
    },
    { key: "status", header: "Status", render: (b) => <StatusBadge status={b.status} daysOverdue={b.days_overdue} /> },
    {
      key: "action",
      header: "Action",
      render: (b) => (
        <LinkButton href={`/occurrences/${b.id}`}>
          Details<span className="sr-only"> of {b.payee_label}</span>
        </LinkButton>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <ListFilterBar
        value={filter}
        onChange={setFilter}
        today={today}
        ignoredBy={tab === "due" ? "The three figures below" : undefined}
      >
        <Select
          label="Show bills for"
          value={property}
          onChange={(e) => setProperty(e.target.value)}
          options={[
            { value: "", label: "Everything" },
            ...properties.map((p) => ({ value: p, label: p })),
            { value: NOT_LINKED, label: "Not linked to a property" },
          ]}
        />
      </ListFilterBar>
      {tab === "due" ? (
        <>
          <StatGrid
            items={[
              { title: "Overdue", value: inr(total(bills.filter((b) => b.due_date < today))) },
              { title: "Due in 7 days", value: inr(total(bills.filter((b) => b.due_date >= today && b.due_date <= week))) },
              { title: "Later", value: inr(total(bills.filter((b) => b.due_date > week))) },
            ]}
          />
          <div className="flex flex-wrap items-center gap-3 rounded-card border border-line-subtle bg-surface p-4">
            <b role="status">
              {chosen.length ? `${chosen.length} selected · ${inr(total(chosen))}` : "Tick the bills you paid together"}
            </b>
            {chosen.length ? (
              <LinkButton href={`/payments/new?bill=${chosen.map((b) => b.id).join(",")}`} primary>
                Pay {chosen.length} in one payment
              </LinkButton>
            ) : null}
            <Button
              variant="ghost"
              onClick={() => setPicked(chosen.length ? new Set() : new Set(shown.filter(canPay).map((b) => b.id)))}
            >
              {chosen.length ? "Clear" : "Select all shown"}
            </Button>
          </div>
        </>
      ) : null}
      {shown.length === 0 ? (
        <EmptyState title="All caught up" body="No bills here." action={<LinkButton href="/">Back to home</LinkButton>} />
      ) : (
        <>
          <p className="text-sm text-fg-secondary">
            {tab === "due" ? "Bills waiting, soonest first. Open a bill for its details." : "Bills. Open a bill for its details."}
          </p>
          <DataTable caption="Bills" columns={columns} rows={shown} rowKey={(b) => b.id} />
        </>
      )}
    </div>
  );
}
