import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { Suspense, type ReactNode } from "react";

import { AccountTransactions } from "@/components/accounts/AccountTransactions";
import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { ManualBillForm } from "@/components/cards/ManualBillForm";
import { PointsChain } from "@/components/cards/PointsChain";
import { UtilisationBar } from "@/components/cards/UtilisationBar";
import { Money } from "@/components/Money";
import { Tabs } from "@/components/ui/Tabs";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CardBill, CardSummaryView, PointsRow } from "@/lib/cards";
import { transactionsTableFor } from "@/lib/accountsApi";
import { cardsGet } from "@/lib/cardsApi";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "Credit card" };

async function CardView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [card, bills, rewards, settings, trend, table] = await Promise.all([
    cardsGet<CardSummaryView>(`/cards/${id}`),
    cardsGet<{ results: CardBill[] }>(`/cards/${id}/bills`),
    cardsGet<{ flags: string[]; history: PointsRow[]; balance: number | null }>(`/cards/${id}/rewards`),
    cardsGet<{ utilisation_threshold: string }>("/card-settings"),
    cardsGet<{ points: { date: string; percent: string | null; state: string }[] }>(
      `/cards/${id}/utilisation-trend`,
    ),
    transactionsTableFor(id),
  ]);
  if (!card) {
    return (
      <Alert tone="warning" title="Card not found">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) {
    // New design (specs/026 US4): transactions first, the rest a tab away.
    const panels: Record<string, ReactNode> = {
      transactions: (
        <div className="space-y-6">
      {table ? (
            <section aria-labelledby="card-transactions" className="space-y-2">
              <h2 id="card-transactions" className="text-lg font-semibold">
                Transactions
              </h2>
              <AccountTransactions {...table} />
            </section>
          ) : null}
        </div>
      ),
      bills: (
        <div className="space-y-8">
      {trend && trend.points.length > 0 ? (
            <section aria-labelledby="trend" className="space-y-2">
              <h2 id="trend" className="text-lg font-semibold">
                Use of the limit at each statement
              </h2>
              <table className="w-full text-sm">
                <caption className="sr-only">Share of the limit in use on each statement date</caption>
                <tbody>
                  {trend.points.map((point) => (
                    <tr key={point.date}>
                      <th scope="row" className="text-left font-normal">
                        {displayDate(point.date)}
                      </th>
                      <td className="tabular">{point.percent === null ? "Unknown" : `${point.percent}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : null}
          <section aria-labelledby="bills" className="space-y-2">
            <h2 id="bills" className="text-lg font-semibold">
              Bills
            </h2>
            {bills && bills.results.length > 0 ? (
              <ul className="space-y-2">
                {bills.results.map((b) => (
                  <li key={b.statement_id} className="flex flex-wrap items-center gap-2">
                    <Link href={`/cards/${id}/bills/${b.statement_id}`} className="underline">
                      {b.due_date ? `Due ${displayDate(b.due_date)}` : "Due date Unknown"}
                    </Link>
                    <Money value={b.total_due} />
                    <BillStatusBadge status={b.status} onTime={b.on_time} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-fg-secondary">No bills yet.</p>
            )}
          </section>
          <ManualBillForm accountId={id} />
        </div>
      ),
      rewards: (
        <div className="space-y-8">
      <section aria-labelledby="points" className="space-y-2">
            <h2 id="points" className="text-lg font-semibold">
              Reward points
            </h2>
            <PointsChain rows={rewards?.history ?? []} flags={rewards?.flags ?? []} />
          </section>
          <nav aria-label="More about this card" className="flex gap-4 text-sm">
            <Link href={`/cards/${id}/emi`} className="underline">
              EMI plans
            </Link>
            <Link href={`/cards/${id}/settings`} className="underline">
              Billing cycle and add-on cards
            </Link>
          </nav>
        </div>
      ),
    };
    return (
      <div className="max-w-reading space-y-6">
      <header className="space-y-1">
          <h1 className="font-serif text-3xl font-semibold">{card.nickname}</h1>
          <p className="text-fg-secondary">
            {card.last4 ? `Ending ${card.last4}` : "Card number not recorded"}
            {card.holders.length ? `, held by ${card.holders.map((h) => h.name).join(" and ")}` : ""}
          </p>
        </header>
        <section aria-labelledby="owed" className="space-y-2">
          <h2 id="owed" className="text-lg font-semibold">
            What you owe
          </h2>
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-fg-secondary">Billed and not yet paid</dt>
              <dd>
                <Money value={card.owed.billed} />
              </dd>
            </div>
            <div>
              <dt className="text-fg-secondary">Spent since the last bill</dt>
              <dd>
                <Money value={card.owed.unbilled} />
              </dd>
            </div>
            <div>
              <dt className="text-fg-secondary">
                EMI principal not yet billed{card.owed.emi_derived ? " (worked out from the plan)" : ""}
              </dt>
              <dd>
                <Money value={card.owed.emi_unbilled} />
              </dd>
            </div>
            <div>
              <dt className="text-fg-secondary">Total</dt>
              <dd className="font-semibold">
                <Money value={card.owed.total} />
              </dd>
            </div>
          </dl>
          <UtilisationBar
            percent={card.utilisation.percent}
            state={card.utilisation.state}
            threshold={settings?.utilisation_threshold ?? "30"}
            label={card.nickname}
          />
        </section>
        <Tabs
          label="Card"
          tabs={[
            { id: "transactions", label: "Transactions" },
            { id: "bills", label: "Bills" },
            { id: "rewards", label: "Rewards and more" },
          ]}
          panels={panels}
        />
      </div>
    );
  }
  return (
    <div className="max-w-reading space-y-8">
      <header className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{card.nickname}</h1>
        <p className="text-fg-secondary">
          {card.last4 ? `Ending ${card.last4}` : "Card number not recorded"}
          {card.holders.length ? `, held by ${card.holders.map((h) => h.name).join(" and ")}` : ""}
        </p>
      </header>
      <section aria-labelledby="owed" className="space-y-2">
        <h2 id="owed" className="text-lg font-semibold">
          What you owe
        </h2>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-fg-secondary">Billed and not yet paid</dt>
            <dd>
              <Money value={card.owed.billed} />
            </dd>
          </div>
          <div>
            <dt className="text-fg-secondary">Spent since the last bill</dt>
            <dd>
              <Money value={card.owed.unbilled} />
            </dd>
          </div>
          <div>
            <dt className="text-fg-secondary">
              EMI principal not yet billed{card.owed.emi_derived ? " (worked out from the plan)" : ""}
            </dt>
            <dd>
              <Money value={card.owed.emi_unbilled} />
            </dd>
          </div>
          <div>
            <dt className="text-fg-secondary">Total</dt>
            <dd className="font-semibold">
              <Money value={card.owed.total} />
            </dd>
          </div>
        </dl>
        <UtilisationBar
          percent={card.utilisation.percent}
          state={card.utilisation.state}
          threshold={settings?.utilisation_threshold ?? "30"}
          label={card.nickname}
        />
      </section>
      {trend && trend.points.length > 0 ? (
        <section aria-labelledby="trend" className="space-y-2">
          <h2 id="trend" className="text-lg font-semibold">
            Use of the limit at each statement
          </h2>
          <table className="w-full text-sm">
            <caption className="sr-only">Share of the limit in use on each statement date</caption>
            <tbody>
              {trend.points.map((point) => (
                <tr key={point.date}>
                  <th scope="row" className="text-left font-normal">
                    {displayDate(point.date)}
                  </th>
                  <td className="tabular">{point.percent === null ? "Unknown" : `${point.percent}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
      <section aria-labelledby="bills" className="space-y-2">
        <h2 id="bills" className="text-lg font-semibold">
          Bills
        </h2>
        {bills && bills.results.length > 0 ? (
          <ul className="space-y-2">
            {bills.results.map((b) => (
              <li key={b.statement_id} className="flex flex-wrap items-center gap-2">
                <Link href={`/cards/${id}/bills/${b.statement_id}`} className="underline">
                  {b.due_date ? `Due ${displayDate(b.due_date)}` : "Due date Unknown"}
                </Link>
                <Money value={b.total_due} />
                <BillStatusBadge status={b.status} onTime={b.on_time} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-secondary">No bills yet.</p>
        )}
      </section>
      <section aria-labelledby="points" className="space-y-2">
        <h2 id="points" className="text-lg font-semibold">
          Reward points
        </h2>
        <PointsChain rows={rewards?.history ?? []} flags={rewards?.flags ?? []} />
      </section>
      {table ? (
        <section aria-labelledby="card-transactions" className="space-y-2">
          <h2 id="card-transactions" className="text-lg font-semibold">
            Transactions
          </h2>
          <AccountTransactions {...table} />
        </section>
      ) : null}
      <nav aria-label="More about this card" className="flex gap-4 text-sm">
        <Link href={`/cards/${id}/emi`} className="underline">
          EMI plans
        </Link>
        <Link href={`/cards/${id}/settings`} className="underline">
          Billing cycle and add-on cards
        </Link>
      </nav>
      <ManualBillForm accountId={id} />
    </div>
  );
}

export default function CardPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the card" rows={6} />}>
      <CardView params={params} />
    </Suspense>
  );
}
