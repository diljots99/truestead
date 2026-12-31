import type { Metadata } from "next";

import { LoanCard } from "@/components/loans/LoanCard";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { cardsGet } from "@/lib/cardsApi";
import type { LoanTotals, LoanView } from "@/lib/loans";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

import { Debts } from "./debts";

export const metadata: Metadata = { title: "Loans" };

export default async function LoansPage() {
  const [list, totals] = await Promise.all([
    cardsGet<{ results: LoanView[] }>("/loans"),
    cardsGet<LoanTotals>("/loans/totals"),
  ]);
  if (!list) {
    return (
      <Alert tone="danger" title="Couldn't load your loans">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <Debts loans={list.results} />;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Loans</h1>
      {totals ? (
        <p className="text-fg-secondary">
          You owe <Money value={totals.total_outstanding} />. Your share is <Money value={totals.my_share} />.
          {totals.unknown_count > 0
            ? ` ${totals.unknown_count} with an unknown balance ${totals.unknown_count === 1 ? "is" : "are"} left out.`
            : ""}
        </p>
      ) : null}
      {list.results.length === 0 ? (
        <p className="max-w-reading text-fg-secondary">You haven&apos;t added a loan yet.</p>
      ) : (
        <ul className="space-y-3">
          {list.results.map((loan) => (
            <LoanCard key={loan.id} loan={loan} />
          ))}
        </ul>
      )}
    </div>
  );
}
