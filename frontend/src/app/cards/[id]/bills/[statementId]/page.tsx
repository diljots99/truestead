import type { Metadata } from "next";
import { Suspense } from "react";

import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { type CardBillLine, CardBillScreen } from "@/components/cards/CardScreens";
import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { toAccountRow } from "@/lib/accountTransactions";
import { transactionsTableFor } from "@/lib/accountsApi";
import { serverApi } from "@/lib/bff";
import { type CardBill, FLAG_WORDS, factWord, type PointsRow } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import { displayDate } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Card bill" };

async function BillView({ params }: { params: Promise<{ id: string; statementId: string }> }) {
  const { id, statementId } = await params;
  const bill = await cardsGet<CardBill>(`/cards/${id}/bills/${statementId}`);
  if (!bill) {
    return (
      <Alert tone="warning" title="Bill not found">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  if (await newDesignOn()) {
    const [statement, rewards, table] = await Promise.all([
      cardsGet<{ statement_date: string; period_start: string | null; period_end: string | null }>(
        `/cards/${id}/statements/${statementId}`,
      ),
      cardsGet<{ history: PointsRow[] }>(`/cards/${id}/rewards`),
      transactionsTableFor(id),
    ]);
    let lines: CardBillLine[] | null = null;
    if (statement?.period_start && statement.period_end && table) {
      const api = await serverApi();
      const found = await api.GET("/financial-accounts/{accountId}/transactions", {
        params: {
          path: { accountId: id },
          query: { from: statement.period_start, to: statement.period_end, order: "oldest", page_size: 100 },
        },
      });
      lines = (found.data?.results ?? [])
        .map((l) => toAccountRow(l, table.ledgerAccountId))
        .flatMap((r) => (r.credit ? [{ entryId: r.entryId, date: r.date, description: r.description, amount: r.credit }] : []));
    }
    const points = rewards?.history.find((p) => p.statement_date === statement?.statement_date)?.closing ?? null;
    return <CardBillScreen bill={bill} cardId={id} points={points} lines={lines} />;
  }
  return (
    <div className="max-w-reading space-y-6">
      <header className="space-y-2">
        <h1 className="font-serif text-3xl font-semibold">{bill.card.nickname} bill</h1>
        <p className="flex flex-wrap items-center gap-2">
          <BillStatusBadge status={bill.status} onTime={bill.on_time} />
          <FactStatusBadge status={factWord(bill.fact_status)} />
          {bill.due_date ? <span>Due {displayDate(bill.due_date)}</span> : <span>Due date Unknown</span>}
        </p>
      </header>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-fg-secondary">Total due</dt>
          <dd>
            <Money value={bill.total_due} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Minimum due</dt>
          <dd>
            <Money value={bill.minimum_due} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Paid so far</dt>
          <dd>
            <Money value={bill.applied} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Left to pay</dt>
          <dd>
            <Money value={bill.remaining} />
          </dd>
        </div>
      </dl>
      {bill.flags.map((flag) => (
        <Alert key={flag} tone="warning" title="Needs a look">
          {FLAG_WORDS[flag] ?? flag} {bill.unconfirmed ? <Money value={bill.unconfirmed} /> : null}
        </Alert>
      ))}
      {bill.interest_warning ? (
        <Alert tone="warning" title="Interest will be charged on what is unpaid">
          {bill.estimate ? (
            <p>
              Estimate: <Money value={bill.estimate.total} /> ({bill.estimate.monthly_rate}% a month plus
              GST). {bill.estimate.method}.
            </p>
          ) : (
            <p>Add the card&apos;s monthly rate under billing cycle to see an estimate.</p>
          )}
        </Alert>
      ) : null}
      {bill.actual_vs_estimate ? (
        <p className="text-sm">
          The next statement charged <Money value={bill.actual_vs_estimate.actual} />; the estimate was{" "}
          <Money value={bill.actual_vs_estimate.estimate} />.
        </p>
      ) : null}
      <section aria-labelledby="payments" className="space-y-2">
        <h2 id="payments" className="text-lg font-semibold">
          Payments counted against this bill
        </h2>
        {bill.payments.length === 0 ? (
          <p className="text-sm text-fg-secondary">No matched payments yet.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {bill.payments.map((p) => (
              <li key={p.entry_id}>
                {displayDate(p.date)}: <Money value={p.amount} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default function BillPage({ params }: { params: Promise<{ id: string; statementId: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the bill" rows={5} />}>
      <BillView params={params} />
    </Suspense>
  );
}
