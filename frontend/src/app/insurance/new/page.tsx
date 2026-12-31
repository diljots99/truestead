import type { Metadata } from "next";
import { Suspense } from "react";

import { type Person, PolicyForm } from "@/components/insurance/PolicyForm";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { NewPolicyScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Add a policy" };

async function Form() {
  const people = await serverGet<{ results?: Person[] }>("/people");
  return <PolicyForm people={people?.results ?? []} />;
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <NewPolicyScreen
        form={
          <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
            <Form />
          </Suspense>
        }
      />
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Add a policy</h1>
      <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
        <Form />
      </Suspense>
    </div>
  );
}
