"use client";

import { useState } from "react";

import { ObligationForm, type Person } from "@/components/obligations/ObligationForm";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Overlays";
import { LinkButton, PageHeader } from "@/components/ui/Page";

/** The Bills screens' heading with the prototype's two actions: add a bill, record a payment. */
export function BillsHeader({ title, description, people }: { title: string; description?: string; people: Person[] }) {
  const [adding, setAdding] = useState(false);
  return (
    <>
      <PageHeader
        title={title}
        description={description}
        actions={
          <>
            <Button onClick={() => setAdding(true)}>Add a bill</Button>
            <LinkButton href="/payments/new">New payment</LinkButton>
          </>
        }
      />
      <Dialog open={adding} onOpenChange={setAdding} title="Add a bill">
        <ObligationForm people={people} newDesign heading="" schedule="one_off" onSaved={() => setAdding(false)} />
      </Dialog>
    </>
  );
}
