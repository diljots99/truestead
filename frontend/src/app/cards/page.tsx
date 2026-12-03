import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { CardSummaryCard } from "@/components/cards/CardSummaryCard";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CardSummaryView } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import type { ApiMoney } from "@/lib/format/money";

export const metadata: Metadata = { title: "Credit cards" };

interface Utilisation {
  threshold: string;
  overall: {
    used: ApiMoney;
    limit: ApiMoney;
    percent: string | null;
    excluded: string[];
    note: string | null;
  };
}

async function CardsView() {
  const [list, util] = await Promise.all([
    cardsGet<{ results: CardSummaryView[] }>("/cards"),
    cardsGet<Utilisation>("/card-utilisation"),
  ]);
  if (!list) {
    return (
      <Alert tone="danger" title="Couldn't load your cards">
        Try again in a moment.
      </Alert>
    );
  }
  if (list.results.length === 0) {
    return (
      <p className="max-w-reading text-fg-secondary">
        You haven&apos;t added a credit card yet. Add one under{" "}
        <Link href="/accounts/new" className="underline">
          Accounts
        </Link>{" "}
        to see its bills here.
      </p>
    );
  }
  const threshold = util?.threshold ?? "30";
  return (
    <div className="space-y-6">
      {util ? (
        <section aria-label="All cards together" className="space-y-1">
          <p className="text-sm text-fg-secondary">Used across cards with a known limit</p>
          <p className="text-2xl">
            <Money value={util.overall.used} /> of <Money value={util.overall.limit} />
            {util.overall.percent ? <span className="ml-2 text-base">({util.overall.percent}%)</span> : null}
          </p>
          {util.overall.note ? (
            <Alert tone="info" title="Some limits are Unknown">
              {util.overall.note} Left out: {util.overall.excluded.join(", ")}.
            </Alert>
          ) : null}
        </section>
      ) : null}
      <div className="grid gap-3 md:grid-cols-2">
        {list.results.map((card) => (
          <CardSummaryCard key={card.account_id} card={card} threshold={threshold} />
        ))}
      </div>
    </div>
  );
}

export default function CardsPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-serif text-3xl font-semibold">Credit cards</h1>
        <nav aria-label="Card pages" className="ml-auto flex gap-4 text-sm">
          <Link href="/dues" className="underline">
            What is due
          </Link>
          <Link href="/cards/costs" className="underline">
            What cards cost
          </Link>
        </nav>
      </div>
      <Suspense fallback={<Skeleton label="Loading your cards" rows={4} />}>
        <CardsView />
      </Suspense>
    </div>
  );
}
