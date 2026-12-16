import type { Metadata } from "next";

import { DebtsSubNav } from "@/components/accounts/DebtsSubNav";
import { CalculatorForm } from "@/components/loans/CalculatorForm";
import { EmiCalculator } from "@/components/loans/LoanForms";
import { PageHeader, ProtoCard } from "@/components/ui/Page";
import { cardsGet } from "@/lib/cardsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import type { LoanView } from "@/lib/loans";

export const metadata: Metadata = { title: "Loan calculators" };

export default async function CalculatorsPage() {
  const list = await cardsGet<{ results: LoanView[] }>("/loans");
  const first = list?.results[0];
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Calculators" />
        <DebtsSubNav current="calculators" />
        <EmiCalculator />
        {first ? (
          <ProtoCard title={`Part-payment or closing ${first.nickname}`}>
            <CalculatorForm loanId={first.id} />
          </ProtoCard>
        ) : null}
      </div>
    );
  }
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
