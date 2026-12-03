import type { Metadata } from "next";

import { LoanForm } from "@/components/loans/LoanForm";
import { cardsGet } from "@/lib/cardsApi";

export const metadata: Metadata = { title: "Add a loan" };

interface Person {
  id: string;
  relationship?: string | null;
  is_platform_user?: boolean;
}

export default async function NewLoanPage() {
  const people = await cardsGet<{ results: Person[] }>("/people", { active: "true" });
  const owner = people?.results.find((p) => p.relationship === "self" || p.is_platform_user);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Add a loan</h1>
      <LoanForm ownerPersonId={owner?.id ?? ""} />
    </div>
  );
}
