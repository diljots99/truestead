import type { Metadata } from "next";
import { Suspense } from "react";

import { PayeeNamesScreen } from "@/components/peopleplace/PayeesScreen";
import { PayeeLinking, type PayeeView } from "@/components/rules/PayeeLinking";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Payees" };

async function Payees() {
  const list = await serverGet<{ results: PayeeView[] }>("/payees");
  if (!list) return <LoadFailed what="your payees" />;
  return <PayeeLinking initial={list.results} />;
}

export default async function PayeesPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Names and lending"
          description="Names seen on statements. Merge the ones that are the same payee, and track money lent and repaid."
        />
        <PayeeNamesScreen />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Payees</h1>
      <p className="max-w-reading text-fg-secondary">Rename a payee, mark one as a person, or merge two that are the same.</p>
      <Suspense fallback={<Skeleton label="Loading your payees" />}>
        <Payees />
      </Suspense>
    </div>
  );
}
