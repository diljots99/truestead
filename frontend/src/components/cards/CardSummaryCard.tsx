import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { UtilisationBar } from "@/components/cards/UtilisationBar";
import { Money } from "@/components/Money";
import type { CardSummaryView } from "@/lib/cards";
import { displayDate } from "@/lib/dates";

/** One card in the list: what it owes, the latest bill and how much of the limit is in use. */
export function CardSummaryCard({ card, threshold }: { card: CardSummaryView; threshold: string }) {
  const bill = card.latest_bill;
  return (
    <article className="space-y-3 rounded-card border border-line-default bg-surface p-4">
      <header className="flex flex-wrap items-baseline gap-2">
        <h3 className="text-lg font-semibold">
          <Link href={`/cards/${card.account_id}`} className="underline">
            {card.nickname}
          </Link>
        </h3>
        {card.last4 ? <MaskedNumber accountId={card.account_id} last4={card.last4} compact /> : null}
      </header>
      <p className="text-sm">
        <span className="text-fg-secondary">You owe </span>
        <Money value={card.owed.total} />
      </p>
      <UtilisationBar
        percent={card.utilisation.percent}
        state={card.utilisation.state}
        threshold={threshold}
        label={card.nickname}
      />
      {bill ? (
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-fg-secondary">Latest bill</span>
          <Money value={bill.total_due} />
          <BillStatusBadge status={bill.status} onTime={bill.on_time} />
          {bill.due_date ? <span>due {displayDate(bill.due_date)}</span> : <span>due date Unknown</span>}
        </p>
      ) : (
        <p className="text-sm text-fg-secondary">No bill yet. Add a statement or enter a bill.</p>
      )}
    </article>
  );
}
