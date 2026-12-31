import type { Metadata } from "next";

import { DebtsSubNav } from "@/components/accounts/DebtsSubNav";
import { LoanForm } from "@/components/loans/LoanForm";
import { NewLoanForm } from "@/components/loans/LoanForms";
import { PageHeader } from "@/components/ui/Page";
import { cardsGet } from "@/lib/cardsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Add a loan" };

interface Person {
  id: string;
  relationship?: string | null;
  is_platform_user?: boolean;
}

export default async function NewLoanPage() {
  const people = await cardsGet<{ results: Person[] }>("/people", { active: "true" });
  const owner = people?.results.find((p) => p.relationship === "self" || p.is_platform_user);
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Add a loan" />
        <DebtsSubNav current="new" />
        <NewLoanForm ownerPersonId={owner?.id ?? ""} today={await requestToday()} />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Add a loan</h1>
      <LoanForm ownerPersonId={owner?.id ?? ""} />
    </div>
  );
}
