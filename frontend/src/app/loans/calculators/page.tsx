import type { Metadata } from "next";

import { CalculatorForm } from "@/components/loans/CalculatorForm";
import { cardsGet } from "@/lib/cardsApi";
import type { LoanView } from "@/lib/loans";

export const metadata: Metadata = { title: "Loan calculators" };

export default async function CalculatorsPage() {
  const list = await cardsGet<{ results: LoanView[] }>("/loans");
  const first = list?.results[0];
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Loan calculators</h1>
      {first ? (
        <CalculatorForm loanId={first.id} />
      ) : (
        <p className="text-fg-secondary">Add a loan to try a part-payment or closing it early.</p>
      )}
    </div>
  );
}
