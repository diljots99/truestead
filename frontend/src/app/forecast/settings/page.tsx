import type { Metadata } from "next";
import { Suspense } from "react";

import { MinimumEditor, PlannedItemForm } from "@/components/forecast/ForecastForms";
import { IncomeProposalCard } from "@/components/forecast/IncomeProposalCard";
import { LateIncomeNotice } from "@/components/forecast/LateIncomeNotice";
import { FlagsBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { ProtoCard } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { Flag, LateEffect, Proposal } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "Forecast settings" };

interface Account {
  id: string;
  nickname: string;
}

async function SettingsView() {
  const [accounts, proposals, income] = await Promise.all([
    serverGet<{ results: Account[] }>("/financial-accounts"),
    forecastGet<{ results: Proposal[] }>("/income-proposals"),
    forecastGet<{ late_effects: LateEffect[] }>("/income-status"),
  ]);
  const names = new Map((accounts?.results ?? []).map((a) => [a.id, a.nickname]));
  if (await newDesignOn()) {
    const flags = await forecastGet<{ results: Flag[] }>("/flags");
    const list = (accounts?.results ?? []).map((a) => ({ id: a.id, name: a.nickname }));
    return (
      <FlagsBody flags={flags?.results ?? []} accounts={list} names={names}>
        <ProtoCard title="Something you know is coming">
          <PlannedItemForm accounts={list} />
        </ProtoCard>
        <ProtoCard title="Income we noticed">
          {(proposals?.results ?? []).length === 0 ? (
            <p className="text-sm text-fg-secondary">Nothing new to confirm.</p>
          ) : (
            proposals?.results.map((p) => <IncomeProposalCard key={p.id} proposal={p} accountName={names.get(p.account_id)} />)
          )}
          <LateIncomeNotice effects={income?.late_effects ?? []} />
        </ProtoCard>
      </FlagsBody>
    );
  }
  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <h2 className="font-medium">Lowest balance to keep</h2>
        {(accounts?.results ?? []).map((a) => (
          <MinimumEditor key={a.id} accountId={a.id} accountName={a.nickname} />
        ))}
      </section>
      <section className="space-y-3">
        <h2 className="font-medium">Something you know is coming</h2>
        <PlannedItemForm accounts={(accounts?.results ?? []).map((a) => ({ id: a.id, name: a.nickname }))} />
      </section>
      <section className="space-y-3">
        <h2 className="font-medium">Income we noticed</h2>
        {(proposals?.results ?? []).length === 0 ? (
          <p className="text-sm text-fg-secondary">Nothing new to confirm.</p>
        ) : (
          proposals?.results.map((p) => (
            <IncomeProposalCard key={p.id} proposal={p} accountName={names.get(p.account_id)} />
          ))
        )}
        <LateIncomeNotice effects={income?.late_effects ?? []} />
      </section>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Forecast settings</h1>
      <Suspense fallback={<Skeleton label="Loading settings" rows={3} />}>
        <SettingsView />
      </Suspense>
    </div>
  );
}
