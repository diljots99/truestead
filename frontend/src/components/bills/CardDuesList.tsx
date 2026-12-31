"use client";

import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { Money } from "@/components/Money";
import { LinkButton } from "@/components/ui/Page";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import type { CardBill } from "@/lib/cards";
import { displayDate } from "@/lib/dates";

const name = (b: CardBill) => `${b.card.nickname}${b.card.last4 ? ` ending ${b.card.last4}` : ""}`;
const href = (b: CardBill) => `/cards/${b.account_id}/bills/${b.statement_id}`;

/** Card bills still to pay, laid out like the prototype's bill list. */
export function CardDuesList({ bills }: { bills: CardBill[] }) {
  const columns: Column<CardBill>[] = [
    {
      key: "bill",
      header: "Bill",
      render: (b) => (
        <>
          <Link href={href(b)} className="font-medium text-fg-link underline">
            {b.card.nickname}
          </Link>
          {b.card.last4 ? <>{" "}<MaskedNumber accountId={b.account_id} last4={b.card.last4} compact /></> : null}
        </>
      ),
    },
    { key: "due", header: "Due", render: (b) => (b.due_date ? displayDate(b.due_date) : "Unknown") },
    { key: "amount", header: "Amount", numeric: true, render: (b) => <Money value={b.total_due} /> },
    { key: "left", header: "Left to pay", numeric: true, render: (b) => <Money value={b.remaining} /> },
    { key: "status", header: "Status", render: (b) => <BillStatusBadge status={b.status} onTime={b.on_time} /> },
    {
      key: "action",
      header: "Action",
      render: (b) => (
        <LinkButton href={href(b)}>
          Details<span className="sr-only"> of {name(b)}</span>
        </LinkButton>
      ),
    },
  ];
  return <DataTable caption="Card bills still to pay, soonest first" columns={columns} rows={bills} rowKey={(b) => b.statement_id} />;
}
