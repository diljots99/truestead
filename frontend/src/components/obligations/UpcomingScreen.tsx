import { cookies } from "next/headers";
import { Suspense } from "react";

import { BillList, type BillRow, type BillTab } from "@/components/bills/BillList";
import { BillsHeader } from "@/components/bills/BillsHeader";
import { Money } from "@/components/Money";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { UpcomingTable } from "@/components/obligations/UpcomingTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { householdToday } from "@/lib/dates";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import type { ObligationItem, UpcomingItem, UpcomingList } from "@/lib/obligations";
import { householdPeople, obligationsGet, obligationsGetAll } from "@/lib/obligationsApi";

/** The new design shows every bill due within a year, as the prototype has no horizon choice. */
const HORIZON = "365";
const STATUSES: Record<BillTab, string[]> = {
  due: [""],
  paid: ["paid", "paid_in_advance"],
  all: ["", "paid", "paid_in_advance", "skipped", "waived", "cancelled"],
};
const SETTLED = new Set(["paid", "paid_in_advance", "skipped", "waived", "cancelled"]);

const TITLES: Record<BillTab, [string, string]> = {
  due: ["Bills to pay", "What you owe to billers, and every detail of each bill. Payments are recorded separately."],
  paid: ["Paid bills", "Bills that a payment has been matched to."],
  all: ["All bills", "Every bill, paid or not."],
};

function Failed() {
  return (
    <Alert tone="danger" title="Couldn't load what is coming up">
      Try again in a moment.
    </Alert>
  );
}

async function NewBills({ show }: { show: BillTab }) {
  const [obligations, ...lists] = await Promise.all([
    obligationsGetAll<ObligationItem>("/obligations"),
    ...STATUSES[show].map((status) =>
      obligationsGetAll<UpcomingItem>("/upcoming", { horizon_days: HORIZON, ...(status ? { status } : {}) }),
    ),
  ]);
  if (!obligations || lists.some((l) => !l)) return <Failed />;
  const by = new Map(obligations.map((o) => [o.id, o]));
  const items = new Map(lists.flatMap((l) => l!).map((i) => [i.id, i]));
  const rows: BillRow[] = [...items.values()]
    .filter((i) => show !== "due" || !SETTLED.has(i.status))
    .map((i) => ({
      ...i,
      property: by.get(i.obligation_id)?.property_label ?? null,
      payable: by.get(i.obligation_id)?.owned_by_other_feature === false,
    }));
  return <BillList bills={rows} tab={show} today={householdToday()} />;
}

async function OldBills({ horizon, show }: { horizon: number; show: BillTab }) {
  const data = await obligationsGet<UpcomingList>("/upcoming", {
    horizon_days: String(horizon),
    ...(show === "paid" ? { status: "paid" } : {}),
  });
  const more =
    show === "all"
      ? await obligationsGet<UpcomingList>("/upcoming", { horizon_days: String(horizon), status: "paid" })
      : null;
  if (data && more) data.items = [...data.items, ...more.items.filter((m) => !data.items.some((d) => d.id === m.id))];
  if (!data) return <Failed />;
  return (
    <div className="space-y-4">
      <HorizonLinks current={horizon} />
      <p className="text-fg-secondary">
        Known so far: <Money value={data.known_total} />
        {data.unknown_amount_count > 0
          ? `, plus ${data.unknown_amount_count} ${data.unknown_amount_count === 1 ? "bill" : "bills"} with no amount yet`
          : ""}
      </p>
      <UpcomingTable items={data.items} />
    </div>
  );
}

async function Body({ searchParams, show }: { searchParams: Promise<{ horizon_days?: string }>; show: BillTab }) {
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  if (newDesign) return <NewBills show={show} />;
  const { horizon_days } = await searchParams;
  const days = Number(horizon_days);
  return <OldBills horizon={[7, 30, 90].includes(days) ? days : 30} show={show} />;
}

async function ScreenHeading({ show }: { show: BillTab }) {
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  if (!newDesign) return <h1 className="font-serif text-3xl font-semibold">Coming up</h1>;
  return <BillsHeader title={TITLES[show][0]} description={TITLES[show][1]} people={await householdPeople()} />;
}

/** The Bills screens: to pay, paid and all. */
export function UpcomingScreen({
  searchParams,
  show = "due",
}: {
  searchParams: Promise<{ horizon_days?: string }>;
  show?: BillTab;
}) {
  return (
    <div className="space-y-6">
      <ScreenHeading show={show} />
      <Suspense fallback={<Skeleton label="Loading what is coming up" rows={4} />}>
        <Body searchParams={searchParams} show={show} />
      </Suspense>
    </div>
  );
}
