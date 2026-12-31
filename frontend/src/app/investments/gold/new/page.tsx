import type { Metadata } from "next";

import { MetalItemForm } from "@/components/investments/MetalItemForm";
import { Alert } from "@/components/ui/Alert";
import { serverApi } from "@/lib/bff";
import { requestToday } from "@/lib/today";
import { InvestmentsFormScreen } from "@/components/wealth/InvestmentsScreens";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Add gold or silver" };

export default async function NewMetalItemPage() {
  const api = await serverApi();
  const people = await api.GET("/people", { params: { query: { active: true } } });
  const list = people.data?.results ?? [];
  const owner = list.find((p) => p.relationship === "self" || p.is_platform_user);
  const form = (
    <>
      {people.data ? (
        <MetalItemForm
          people={list.map((p) => ({ id: p.id, display_name: p.display_name }))}
          ownerPersonId={owner?.id ?? ""}
          today={await requestToday()}
        />
      ) : (
        <Alert tone="danger" title="Couldn't load the form">
          Try again in a moment.
        </Alert>
      )}
    </>
  );
  if (await newDesignOn()) {
    return (
      <InvestmentsFormScreen title="Add gold or silver" current="/investments/gold/new">
        {form}
      </InvestmentsFormScreen>
    );
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Add gold or silver</h1>
      {form}
    </main>
  );
}
