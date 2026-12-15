import type { Metadata } from "next";
import { Suspense } from "react";

import type { ProposalView } from "@/components/rules/LearnRulePrompt";
import { ProposalsScreen } from "@/components/peopleplace/ProposalsScreen";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { ProposalsList } from "@/components/rules/ProposalsList";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed, loadChoices } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Proposed rules" };

async function Proposals() {
  const [list, choices] = await Promise.all([
    serverGet<{ results: ProposalView[] }>("/categorisation/rule-proposals"),
    loadChoices(),
  ]);
  if (!list || !choices) return <LoadFailed what="proposed rules" />;
  if (await newDesignOn()) return <ProposalsScreen initial={list.results} categories={choices} />;
  return <ProposalsList initial={list.results} categories={choices} />;
}

export default async function ProposalsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Suggested rules" description="Rules suggested from how you categorised before. Nothing happens until you accept a rule." />
        <Suspense fallback={<Skeleton label="Loading suggested rules" />}>
          <Proposals />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Proposed rules</h1>
      <p className="max-w-reading text-fg-secondary">Nothing happens until you accept a rule.</p>
      <Suspense fallback={<Skeleton label="Loading proposed rules" />}>
        <Proposals />
      </Suspense>
    </div>
  );
}
