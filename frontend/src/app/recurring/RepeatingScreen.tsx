import { Suspense, type ReactNode } from "react";

import { BillsHeader } from "@/components/bills/BillsHeader";
import { RepeatingList, type RepeatingRow } from "@/components/bills/RepeatingList";
import { AutopayWarnings, type AutopayCheck } from "@/components/obligations/MandateForm";
import { PendingChanges, type PendingChange } from "@/components/obligations/DuplicateList";
import { ObligationForm } from "@/components/obligations/ObligationForm";
import { Alert } from "@/components/ui/Alert";
import { SectionCard } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { householdToday } from "@/lib/dates";
import type { ObligationItem, UpcomingItem } from "@/lib/obligations";
import { householdPeople, obligationsGet, obligationsGetAll } from "@/lib/obligationsApi";

async function Body({ expected }: { expected?: ReactNode }) {
  const [obligations, coming, people, checks, pending] = await Promise.all([
    obligationsGetAll<ObligationItem>("/obligations"),
    obligationsGetAll<UpcomingItem>("/upcoming", { horizon_days: "365" }),
    householdPeople(),
    obligationsGet<{ items: AutopayCheck[] }>("/autopay-checks"),
    obligationsGet<{ items: PendingChange[] }>("/connector/pending-changes"),
  ]);
  if (!obligations || !coming) {
    return (
      <Alert tone="danger" title="Couldn't load your repeating bills">
        Try again in a moment.
      </Alert>
    );
  }
  const names = new Map(people.map((p) => [p.id, p.name]));
  const rows: RepeatingRow[] = obligations.map((o) => ({
    ...o,
    nextDue:
      coming
        .filter((i) => i.obligation_id === o.id && !["paid", "paid_in_advance"].includes(i.status))
        .map((i) => i.due_date)
        .sort()[0] ?? null,
    who: names.get(o.terms?.at(-1)?.responsible_person_id ?? "") ?? "Unknown",
  }));
  return (
    <div className="space-y-4">
      <AutopayWarnings checks={checks?.items ?? []} />
      <PendingChanges changes={pending?.items ?? []} />
      <RepeatingList rows={rows} today={householdToday()} />
      <SectionCard title="Add a repeating bill">
        <ObligationForm people={people} newDesign heading="" />
      </SectionCard>
      {expected}
      <p className="text-sm text-fg-secondary">
        Possible duplicates are offered for merging. Expected items from your records can be added here too.
      </p>
    </div>
  );
}

/** The prototype's Bills "Repeating" tab. */
export async function RepeatingScreen({ expected }: { expected?: ReactNode }) {
  return (
    <div className="space-y-4">
      <BillsHeader title="Repeating bills" people={await householdPeople()} />
      <Suspense fallback={<Skeleton label="Loading your repeating bills" rows={4} />}>
        <Body expected={expected} />
      </Suspense>
    </div>
  );
}
