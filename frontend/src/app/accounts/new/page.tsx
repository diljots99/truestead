import type { Metadata } from "next";
import { Suspense } from "react";

import { NewAccountForm } from "@/components/accounts/NewAccountForm";
import { NewAccountPanel } from "@/components/accounts/NewAccountPanel";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { moneyAccounts } from "@/lib/accounts";
import { requestToday } from "@/lib/today";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Add an account" };

async function NewAccount() {
  const api = await serverApi();
  const [institutions, people, accounts] = await Promise.all([
    api.GET("/institutions"),
    api.GET("/people", { params: { query: { active: true } } }),
    api.GET("/financial-accounts"),
  ]);
  if (!institutions.data || !people.data) {
    return (
      <Alert tone="danger" title="Couldn't load the form">
        Only the household owner can add accounts. Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const list = people.data.results ?? [];
  const owner = list.find((p) => p.relationship === "self" || p.is_platform_user);
  const Form = (await newDesignOn()) ? NewAccountForm : NewAccountPanel;
  return (
    <Form
      linkable={moneyAccounts(accounts.data?.results ?? [])}
      institutions={institutions.data
        .filter((i) => i.code)
        .map((i) => ({ code: i.code as string, name: i.name }))}
      people={list.map((p) => ({ id: p.id, display_name: p.display_name }))}
      ownerPersonId={owner?.id ?? ""}
      today={await requestToday()}
    />
  );
}

export default function NewAccountPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Add an account</h1>
      <Suspense fallback={<Skeleton label="Loading the form" rows={6} />}>
        <NewAccount />
      </Suspense>
    </div>
  );
}
