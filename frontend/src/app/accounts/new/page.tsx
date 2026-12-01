import type { Metadata } from "next";
import { Suspense } from "react";

import { AccountForm } from "@/components/accounts/AccountForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { householdToday } from "@/lib/dates";

export const metadata: Metadata = { title: "Add an account" };

async function NewAccount() {
  const api = await serverApi();
  const [institutions, people] = await Promise.all([
    api.GET("/institutions"),
    api.GET("/people", { params: { query: { active: true } } }),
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
  return (
    <AccountForm
      institutions={institutions.data
        .filter((i) => i.code)
        .map((i) => ({ code: i.code as string, name: i.name }))}
      people={list.map((p) => ({ id: p.id, display_name: p.display_name }))}
      ownerPersonId={owner?.id ?? ""}
      today={householdToday()}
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
