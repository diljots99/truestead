import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import type { RuleView } from "@/components/rules/RuleEditor";
import { RulesManager } from "@/components/rules/RulesManager";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed, loadChoices } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Rules" };

async function Rules() {
  const [rules, choices] = await Promise.all([
    serverGet<{ results: RuleView[] }>("/categorisation/rules?origin=owner"),
    loadChoices(),
  ]);
  if (!rules || !choices) return <LoadFailed what="your rules" />;
  return <RulesManager initial={rules.results} categories={choices} />;
}

export default function RulesPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Rules</h1>
      <p className="max-w-reading text-fg-secondary">
        Rules give a category to lines that match. They run on their own, and you can always change a line.
      </p>
      <nav aria-label="Rules" className="flex gap-4 text-sm">
        <Link href="/rules/proposals" className="underline">
          Proposed rules
        </Link>
        <Link href="/rules/payees" className="underline">
          Payees
        </Link>
        <Link href="/settings/categorisation" className="underline">
          Starter rules and settings
        </Link>
      </nav>
      <Suspense fallback={<Skeleton label="Loading your rules" />}>
        <Rules />
      </Suspense>
    </div>
  );
}
