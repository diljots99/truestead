import type { Metadata } from "next";

import { HoldingForm } from "@/components/investments/HoldingForm";
import { Alert } from "@/components/ui/Alert";
import { serverApi } from "@/lib/bff";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Add an investment" };

export default async function NewHoldingPage() {
  const api = await serverApi();
  const people = await api.GET("/people", { params: { query: { active: true } } });
  const list = people.data?.results ?? [];
  const owner = list.find((p) => p.relationship === "self" || p.is_platform_user);
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Add an investment</h1>
      {people.data ? (
        <HoldingForm
          people={list.map((p) => ({ id: p.id, display_name: p.display_name }))}
          ownerPersonId={owner?.id ?? ""}
          today={await requestToday()}
        />
      ) : (
        <Alert tone="danger" title="Couldn't load the form">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
