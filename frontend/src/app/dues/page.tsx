import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CardBill } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "What is due" };

async function DuesView() {
  const dues = await cardsGet<{ results: CardBill[] }>("/card-dues");
  if (!dues) {
    return (
      <Alert tone="danger" title="Couldn't load what is due">
        Try again in a moment.
      </Alert>
    );
  }
  if (dues.results.length === 0) {
    return <p className="text-fg-secondary">Nothing is due on your cards.</p>;
  }
  return (
    <table className="w-full max-w-reading text-sm">
      <caption className="sr-only">Card bills still to pay, soonest first</caption>
      <thead>
        <tr className="text-left text-fg-secondary">
          <th scope="col">Card</th>
          <th scope="col">Due</th>
          <th scope="col" className="text-right">
            Left to pay
          </th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {dues.results.map((bill) => (
          <tr key={bill.statement_id}>
            <th scope="row" className="text-left font-normal">
              <Link href={`/cards/${bill.account_id}/bills/${bill.statement_id}`} className="underline">
                {bill.card.nickname}
                {bill.card.last4 ? ` ending ${bill.card.last4}` : ""}
              </Link>
            </th>
            <td>{bill.due_date ? displayDate(bill.due_date) : "Unknown"}</td>
            <td className="text-right">
              <Money value={bill.remaining} />
            </td>
            <td>
              <BillStatusBadge status={bill.status} onTime={bill.on_time} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function DuesPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">What is due</h1>
      <Suspense fallback={<Skeleton label="Loading what is due" rows={4} />}>
        <DuesView />
      </Suspense>
    </div>
  );
}
