"use client";

import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { EmptyState } from "@/components/ui/EmptyState";
import { LinkButton, SubTabs } from "@/components/ui/Page";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import type { BillPayment } from "@/lib/obligations";

export const howWords = (p: BillPayment) =>
  p.method ? `${p.method}${p.reference ? ` ${p.reference}` : ""}` : p.description || "Bank line";
export const stateWords = (p: BillPayment) => (p.state === "active" ? "Active" : "Reversed");

/** The prototype's payments list: all payments, or only those with money left over. */
export function PaymentsList({ payments, show }: { payments: BillPayment[]; show: "all" | "unapplied" }) {
  const rows =
    show === "unapplied"
      ? payments.filter((p) => p.state === "active" && new Decimal(p.not_applied.amount).gt(0))
      : payments;
  const columns: Column<BillPayment>[] = [
    {
      key: "date",
      header: "Date",
      render: (p) => (
        <Link href={`/payments/${p.id}`} className="font-medium text-fg-link underline">
          {displayDate(p.date)}
        </Link>
      ),
    },
    { key: "how", header: "How", render: howWords },
    { key: "from", header: "From", render: (p) => p.account_label },
    { key: "paid", header: "Paid", numeric: true, render: (p) => <Money value={p.total} /> },
    {
      key: "bills",
      header: "Bills covered",
      render: (p) => (
        <span>
          {p.bills.map((b, i) => (
            <span key={b.match_id}>
              {i ? ", " : ""}
              <Link href={`/occurrences/${b.occurrence_id}`} className="text-fg-link underline">
                {b.payee_label}
              </Link>
            </span>
          ))}
        </span>
      ),
    },
    { key: "spare", header: "Not applied", numeric: true, render: (p) => <Money value={p.not_applied} /> },
    { key: "state", header: "State", render: stateWords },
  ];
  return (
    <div className="space-y-4">
      <SubTabs
        label="Payment views"
        current={show}
        tabs={[
          { id: "all", label: "All payments", href: "/payments" },
          { id: "unapplied", label: "With money left over", href: "/payments?show=unapplied" },
        ]}
      />
      {rows.length === 0 ? (
        <EmptyState title="All caught up" body="No payments here." action={<LinkButton href="/">Back to home</LinkButton>} />
      ) : (
        <DataTable caption="Payments, newest first" columns={columns} rows={rows} rowKey={(p) => p.id} />
      )}
    </div>
  );
}
