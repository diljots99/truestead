import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { Money } from "@/components/Money";
import type { CardBill } from "@/lib/cards";
import { displayDate } from "@/lib/dates";

/** Card bills still to pay, soonest first. */
export function DuesTable({ bills }: { bills: CardBill[] }) {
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
        {bills.map((bill) => (
          <tr key={bill.statement_id}>
            <th scope="row" className="text-left font-normal">
              <Link href={`/cards/${bill.account_id}/bills/${bill.statement_id}`} className="underline">
                {bill.card.nickname}
              </Link>
              {bill.card.last4 ? <>{" "}<MaskedNumber accountId={bill.account_id} last4={bill.card.last4} compact /></> : null}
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
